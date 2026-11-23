"""Procesos en segundo plano de ReMaKET, uno por integración o tarea.

Cada worker se nombra por el sistema con el que habla o por lo que hace
(``isard`` → servicio ``isard-worker``) y carga solo las credenciales que
necesita: comprometer uno no da acceso a los sistemas de los demás.
"""
