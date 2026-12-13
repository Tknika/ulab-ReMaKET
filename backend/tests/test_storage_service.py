"""Tests del servicio de almacenamiento `app.services.storage_service` (Fase 3).

No se conecta a S3: se prueban la validación, el naming y el mapeo de
errores, que es la lógica que se extrajo del router.
"""

import pytest

from app.config import settings
from app.exceptions import (
    NotFoundError,
    PayloadTooLargeError,
    ServiceUnavailableError,
    StorageError,
    UnsupportedMediaTypeError,
)
from app.services import storage_service


class TestResolveContentType:
    def test_respeta_el_content_type_explicito(self) -> None:
        assert storage_service.resolve_content_type("a.png", "image/png") == "image/png"

    def test_deduce_del_nombre_si_viene_vacio(self) -> None:
        assert storage_service.resolve_content_type("foto.png", "") == "image/png"

    def test_deduce_del_nombre_si_es_octet_stream(self) -> None:
        assert (
            storage_service.resolve_content_type("doc.pdf", "application/octet-stream")
            == "application/pdf"
        )

    def test_devuelve_vacio_si_no_puede_deducir(self) -> None:
        assert storage_service.resolve_content_type("archivo.zzz", "") == ""

    def test_maneja_filename_none(self) -> None:
        assert storage_service.resolve_content_type(None, "") == ""


class TestValidateUpload:
    @pytest.mark.parametrize(
        "mime",
        ["image/jpeg", "image/png", "image/webp", "image/svg+xml", "application/pdf"],
    )
    def test_acepta_todos_los_tipos_permitidos(self, mime: str) -> None:
        storage_service.validate_upload(mime, 1024)

    def test_rechaza_tipo_no_permitido(self) -> None:
        with pytest.raises(UnsupportedMediaTypeError) as exc:
            storage_service.validate_upload("application/zip", 1024)
        assert exc.value.status_code == 415

    def test_rechaza_archivo_demasiado_grande(self) -> None:
        too_big = storage_service.max_upload_bytes() + 1
        with pytest.raises(PayloadTooLargeError) as exc:
            storage_service.validate_upload("image/png", too_big)
        assert exc.value.status_code == 413

    def test_acepta_archivo_justo_en_el_limite(self) -> None:
        storage_service.validate_upload("image/png", storage_service.max_upload_bytes())

    def test_el_limite_deriva_de_la_configuracion(self) -> None:
        assert storage_service.max_upload_bytes() == settings.max_upload_size_mb * 1024 * 1024


class TestBuildObjectName:
    def test_las_imagenes_van_a_la_carpeta_images(self) -> None:
        assert storage_service.build_object_name("image/png").startswith("images/")

    def test_los_pdf_van_a_la_carpeta_docs(self) -> None:
        assert storage_service.build_object_name("application/pdf").startswith("docs/")

    @pytest.mark.parametrize(
        ("mime", "ext"),
        [
            ("image/jpeg", ".jpg"),
            ("image/png", ".png"),
            ("image/webp", ".webp"),
            ("image/svg+xml", ".svg"),
            ("application/pdf", ".pdf"),
        ],
    )
    def test_usa_la_extension_correcta(self, mime: str, ext: str) -> None:
        assert storage_service.build_object_name(mime).endswith(ext)

    def test_genera_nombres_unicos(self) -> None:
        names = {storage_service.build_object_name("image/png") for _ in range(50)}
        assert len(names) == 50


class TestStreamChunks:
    def test_itera_el_contenido_y_cierra_la_respuesta(self) -> None:
        closed = {"value": False}

        class FakeResponse:
            def stream(self, _size: int):
                yield b"a"
                yield b"b"

            def close(self) -> None:
                closed["value"] = True

            def release_conn(self) -> None:
                pass

        chunks = list(storage_service.stream_chunks(FakeResponse()))
        assert chunks == [b"a", b"b"]
        assert closed["value"] is True

    def test_cierra_la_respuesta_aunque_falle_el_stream(self) -> None:
        closed = {"value": False}

        class BrokenResponse:
            def stream(self, _size: int):
                yield b"a"
                raise RuntimeError("conexión rota")

            def close(self) -> None:
                closed["value"] = True

            def release_conn(self) -> None:
                pass

        with pytest.raises(RuntimeError):
            list(storage_service.stream_chunks(BrokenResponse()))
        assert closed["value"] is True


class TestGuessMediaType:
    def test_usa_la_cabecera_si_existe(self) -> None:
        assert (
            storage_service.guess_media_type("x.bin", {"Content-Type": "image/png"})
            == "image/png"
        )

    def test_deduce_del_nombre_si_no_hay_cabecera(self) -> None:
        assert storage_service.guess_media_type("foto.png") == "image/png"

    def test_fallback_generico(self) -> None:
        assert (
            storage_service.guess_media_type("archivo.zzz") == "application/octet-stream"
        )


class TestOpenObjectErrors:
    def test_objeto_inexistente_lanza_not_found(self, monkeypatch) -> None:
        from minio.error import S3Error

        def _raise(_operation):
            raise S3Error(
                code="NoSuchKey",
                message="no existe",
                resource="x",
                request_id="1",
                host_id="1",
                response=None,
            )

        monkeypatch.setattr(storage_service, "_run_storage_operation", _raise)
        with pytest.raises(NotFoundError) as exc:
            storage_service.open_object("images/no-existe.png")
        assert exc.value.status_code == 404

    def test_error_s3_generico_lanza_storage_error(self, monkeypatch) -> None:
        from minio.error import S3Error

        def _raise(_operation):
            raise S3Error(
                code="AccessDenied",
                message="denegado",
                resource="x",
                request_id="1",
                host_id="1",
                response=None,
            )

        monkeypatch.setattr(storage_service, "_run_storage_operation", _raise)
        with pytest.raises(StorageError) as exc:
            storage_service.open_object("images/x.png")
        assert exc.value.status_code == 500


class TestUploadBytesErrors:
    def test_error_s3_al_subir_lanza_storage_error(self, monkeypatch) -> None:
        from minio.error import S3Error

        def _raise(_operation):
            raise S3Error(
                code="InternalError",
                message="fallo",
                resource="x",
                request_id="1",
                host_id="1",
                response=None,
            )

        monkeypatch.setattr(storage_service, "_run_storage_operation", _raise)
        with pytest.raises(StorageError):
            storage_service.upload_bytes(b"datos", "image/png")

    def test_subida_correcta_devuelve_el_nombre_del_objeto(self, monkeypatch) -> None:
        monkeypatch.setattr(
            storage_service, "_run_storage_operation", lambda _op: None
        )
        name = storage_service.upload_bytes(b"datos", "image/png")
        assert name.startswith("images/")
        assert name.endswith(".png")


class TestCredenciales:
    @pytest.mark.parametrize(
        ("access_key", "secret_key", "missing"),
        [
            ("", "", "S3_ACCESS_KEY y S3_SECRET_KEY"),
            ("GK" + "0" * 24, "", "S3_SECRET_KEY"),
            ("", "0" * 64, "S3_ACCESS_KEY"),
        ],
    )
    def test_sin_claves_s3_responde_503_sin_conectar(
        self, monkeypatch, access_key: str, secret_key: str, missing: str
    ) -> None:
        """Sin claves no se intenta ningún endpoint: Minio iría como anónimo y Garage lo rechazaría sin más."""
        monkeypatch.setattr(settings, "s3_access_key", access_key)
        monkeypatch.setattr(settings, "s3_secret_key", secret_key)

        def _no_debe_conectar(_endpoint):
            raise AssertionError("no debe crear un cliente S3 sin claves")

        monkeypatch.setattr(storage_service, "_create_client", _no_debe_conectar)
        with pytest.raises(ServiceUnavailableError, match=f"Falta {missing}") as exc:
            storage_service.upload_bytes(b"datos", "image/png")
        assert exc.value.status_code == 503
