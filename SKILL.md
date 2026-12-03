---
name: donweb-ftp-deploy
description: Audita, simula y publica artefactos web en hosting DonWeb por FTP o FTPS con un plan verificable. Usala para entregas estáticas de cualquier framework o paquetes PHP preparados para el hosting compartido.
metadata:
  version: "1.1.0"
---

1. Identificá el proyecto, comando de producción, artefacto y rutas esperadas. Revisá el paquete por archivos ajenos, secretos y dependencias de servidor. Ejecutá `python3 scripts/deploy.py audit --project RUTA --output ARTEFACTO`. Audit inspecciona los archivos locales existentes.
2. Leé [la guía de DonWeb](references/donweb.md). Consultá al usuario por datos faltantes del panel. Pedí que habilite las credenciales en el entorno del proceso. Verificá qué dominio sirve el directorio FTP y usá FTPS explícito por defecto. Si el plan solo admite FTP en claro, explicá el riesgo y pedí confirmación antes de pasar `--protocol ftp --allow-insecure-ftp`.
3. Para una conexión de sólo lectura, autenticá, confirmá PWD, navegá con MLSD y descargá sólo las rutas expresamente autorizadas mediante RETR. Calculá SHA-256 local y comparalo con la fuente esperada. No infieras identidad por nombre o tamaño: exigí hash coincidente.
4. Ejecutá dry-run con el destino confirmado. Agregá `--build` al final si corresponde compilar. Presentá inventario, nuevos, modificados, idénticos y excluidos. Confirmá la propiedad de cada archivo modificado y repetí la simulación con un `--replace` por cada reemplazo propuesto.
5. Pedí autorización explícita para publicar ese plan y su identificador. Solo después ejecutá deploy con los mismos argumentos de selección y destino, sin `--build` y con `--approve ID`. Si cambia el plan, repetí la simulación y la aprobación. El script valida el directorio y compara bytes remotos antes de escribir. Dejá el informe JSON fuera del artefacto.
6. Para validar escritura FTP de forma independiente, pedí autorización explícita para una prueba temporal en un directorio nuevo, aleatorio y previamente comprobado como inexistente. Usá un nombre de archivo único, contenido sintético no sensible y modo binario (STOR). Descargá con RETR, verificá tamaño y SHA-256, y sólo después eliminá ese archivo con DELE y el directorio propio vacío con RMD. Nunca uses rutas operativas, no sobrescribas, no uses borrado recursivo y detente ante cualquier discrepancia. Registra cada paso y verifica MLSD final sin residuos.
7. No confundas permisos FTP con permisos PHP-FPM. FTP no demuestra propietario efectivo del proceso web, open_basedir, escritura PHP, flock, fsync ni rename atómico. Esas comprobaciones requieren ejecución controlada bajo el pool PHP-FPM y autorización separada.
8. Revisá las comprobaciones HTTP y el registro de transferencias. Ante un fallo, seguí el [procedimiento de recuperación](references/donweb.md#recuperación).

La skill puede usar operaciones FTP estándar adicionales sobre la misma conexión FTPS autenticada para auditorías y pruebas temporales autorizadas. El script `deploy.py` sigue siendo el único flujo automatizado de publicación de releases; no presentes RETR/STOR/DELE/RMD manuales como comandos CLI incorporados.
