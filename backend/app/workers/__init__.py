"""Procesos en segundo plano de ReMaKET, uno por integración o tarea.

Cada worker se nombra por el sistema con el que habla o por lo que hace
(``isard`` → servicio ``isard-worker``) y carga solo las credenciales que
necesita: comprometer uno no da acceso a los sistemas de los demás.

Un worker que escucha el bus de eventos (``event_listener.Wakeup``) lo hace
con el token de ``EVENT_TOKEN`` en su módulo, y sus reglas están en
``app/events/<nombre>_worker.py``: ``tests/test_events.py`` comprueba que
coinciden.
"""
