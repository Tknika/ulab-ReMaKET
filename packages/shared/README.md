# @remaket/shared

> ⚠️ **Paquete sin uso y desincronizado.** No lo importa ningún módulo del
> frontend ni del backend.

## Estado actual

Este paquete se creó como posible fuente única de contratos compartidos, pero
**nunca llegó a consumirse**: no hay ninguna referencia a `@remaket/shared` en
`frontend/` ni en `backend/`.

Además, sus tipos han divergido de los que realmente usa la aplicación:

| Concepto | `packages/shared` | `frontend/src/types/index.ts` |
|---|---|---|
| Convención de campos | `camelCase` | `snake_case` (espejo de Pydantic) |
| `AuthUser` | sin `must_change_password` | con `must_change_password` |
| `PublicAvailabilitySlot` | sin `capacity`/`reservationsCount` | con ambos |
| `ManagedMockupInput` | `name` plano | `translations[]` anidadas |
| `AdminStatistics` | `Summary`/`Row`/`Result` | estructura distinta |

La fuente de verdad real de los contratos es **`backend/app/schemas/`**
(Pydantic), y `frontend/src/types/index.ts` es su espejo manual.

## Opciones para resolverlo

1. **Eliminar el paquete** (recomendado si no se va a usar): borrar
   `packages/shared/` y la mención en `SPEC-PYTHON.md`.
2. **Consumirlo de verdad**: alinear la convención con `snake_case`, completar
   los campos que faltan y hacer que `frontend/` importe desde aquí. Requiere
   unificar antes el contrato con los schemas Pydantic.
3. **Generar los tipos automáticamente** desde OpenAPI
   (`openapi-typescript`) y descartar este paquete.

Mientras no se tome una decisión, este paquete **no debe usarse** para evitar
introducir tipos divergentes.
