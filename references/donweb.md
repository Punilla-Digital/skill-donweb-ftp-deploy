# Preparación, auditoría y recuperación en DonWeb

## Destino y conexión

Consultá el acceso FTP en Mi Cuenta o en Ferozo. Registrá el host, puerto, protocolo, directorio visible por FTP y URL pública exacta. La guía de Web Hosting y WordPress Hosting describe FTPS explícito cuando el servidor exige TLS y `public_html` como raíz web. En esos planes, los dominios múltiples pueden compartir el contenido de esa raíz. Verificá el alcance en el servicio contratado y el mapeo de cada dominio antes de confirmar el destino. [Guía oficial de archivos y FTP](https://soporte.donweb.com/es/articles/15970801-web-hosting-y-wordpress-hosting-gestionar-archivos-por-ftp-y-desde-el-administrador-de-ferozo)

`www` puede ser un alias o un directorio distinto según el panel. Algunos usuarios FTP quedan confinados a su raíz y ven `/` como directorio web. Confirmá el mapeo con el panel y usá el PWD canónico absoluto. FTPS explícito es el predeterminado, valida el certificado y cifra control y datos. Si el servicio solo admite FTP en claro y se confirma la excepción, pasá `--protocol ftp --allow-insecure-ftp` tanto en Dry-run como en Deploy. Sin esa opción, FTP se bloquea antes del build y de la conexión. Con ella, el script advierte en stderr que las credenciales y los datos viajan en texto claro. Un fallo de FTPS detiene la conexión. El script necesita MLSD para distinguir archivos, directorios y tipos incompatibles.

Las credenciales no pertenecen a la skill, al repositorio, a los argumentos visibles ni a los informes. Proporcioná `DONWEB_FTP_USER` y `DONWEB_FTP_PASSWORD` desde el entorno seguro del proceso o un gestor de secretos. No imprimas valores ni los copies a archivos versionados. Un perfil de FileZilla puede servir como fuente local sólo si el usuario autorizó expresamente su uso; no asumas que la skill lo lee automáticamente ni registres la contraseña recuperada.

## Auditoría de sólo lectura

1. Conectá por FTPS explícito usando un contexto TLS con validación de CA y hostname.
2. Autenticá sin imprimir usuario sensible ni contraseña. Activá protección del canal de datos con `PROT P`.
3. Confirmá el directorio remoto con `PWD`; no supongas que `/` equivale a `public_html`.
4. Usá `MLSD` para listar tipos y nombres. Navegá sólo bajo el destino confirmado y rechazá rutas con `..`, separadores inesperados o enlaces no verificados.
5. Para descargar un archivo autorizado, usá `RETR` en modo binario hacia un archivo local nuevo con permisos restrictivos. Compará SHA-256 contra una referencia conocida. Tamaño y nombre no demuestran identidad.
6. Guardá el informe fuera del artefacto y sin secretos. Si la conexión se interrumpe, comprobá el estado antes de reintentar.

## Prueba temporal de escritura FTPS

Esta prueba valida únicamente las capacidades del usuario FTP. No acredita permisos de PHP-FPM ni debe confundirse con un despliegue.

Requiere aprobación explícita del usuario para escribir y borrar un temporal en el hosting indicado.

1. Confirmá de nuevo host, PWD y directorio padre autorizado. Elegí un nombre aleatorio y comprobá con MLSD que no exista. Nunca reutilices un nombre.
2. Creá un directorio hijo propio con `MKD`. Si el nombre existe o el servidor responde de forma ambigua, detenete; no lo reutilices ni lo borres.
3. Generá localmente un archivo sintético pequeño, sin datos reales ni secretos. Calculá su tamaño y SHA-256.
4. Subilo en modo binario mediante `STOR` con nombre único. No uses append ni sobrescritura.
5. Descargalo mediante `RETR` a un archivo local nuevo. Compará byte por byte, tamaño y SHA-256. Una respuesta positiva del servidor no sustituye esta verificación.
6. Antes de limpiar, verificá que el directorio siga siendo el creado por esta ejecución y que contenga únicamente el archivo de prueba esperado. Comprobá su hash remoto y eliminá sólo ese archivo con `DELE`.
7. Confirmá por `MLSD` que el directorio está vacío y ejecutá `RMD` únicamente sobre ese directorio propio. Verificá que ya no aparezca.
8. Si cualquier paso falla, no improvises un borrado. Conservá el nombre aleatorio y el estado observado en el informe para una limpieza manual autorizada.

No uses `DELE` sobre archivos preexistentes, comodines, borrado recursivo ni directorios de aplicación. No pruebes en `md-update-access`, `md-update-inbox`, `md-updates`, `.env`, almacenamiento de documentos ni rutas que contengan datos de clientes.

## Artefacto y publicación

- Astro estático usa `dist` por defecto. Pasá `--output` si se configuró otro directorio y `--build` con el comando de producción al final del Dry-run. Seleccioná la variante aprobada del proyecto.
- Para HTML sin build, confirmá la carpeta de entrega con `--output`. Usá `--output .` para una raíz que ya contiene exclusivamente la entrega revisada.
- Para PHP pasá `--php --output PAQUETE` con `index.php`, código y dependencias de ejecución preparadas. Verificá versión, extensiones y configuración PHP en el panel. Gestioná configuración confidencial y base de datos mediante el procedimiento del proyecto. Un sitio SSR que requiere un proceso Node necesita un servicio de ejecución compatible.
- Usá `--expect` para rutas críticas y recursos conocidos. Los filtros detectan patrones comunes de desarrollo, backup y secretos. Revisá el inventario y el contenido del paquete antes de aprobarlo, incluidos archivos PHP, HTML, JavaScript generado y reglas `.htaccess`.
- Audit inspecciona el artefacto sin conexión. Dry-run puede ejecutar un build local, lista el destino y lee candidatos remotos por FTP. Deploy requiere una aprobación ligada al destinatario, contenido y estado observado. Cada reemplazo necesita su propia confirmación con `--replace RUTA`. En todos los modos guardá el JSON fuera del artefacto.
- Después de la transferencia se comprueban la portada, rutas esperadas, recursos estáticos, sitemap XML, robots y un 404 de prueba. Para recursos estáticos también se compara SHA-256. Para PHP dinámico, las respuestas HTTP deben evaluarse según las rutas y autenticación del proyecto.

## Límites de FTP frente al runtime web

Una sesión FTP valida autenticación, navegación y permisos del usuario FTP. No demuestra el propietario ni los permisos efectivos de PHP-FPM, `open_basedir`, extensiones PHP, escritura desde el pool web, `flock`, `fsync`, `rename` atómico, sesiones ni acceso a MySQL. No concluyas que un directorio es escribible por PHP porque STOR haya funcionado. Esas pruebas requieren un diagnóstico separado, temporal, restringido y ejecutado bajo el pool PHP-FPM real.

## Recuperación

Conservá el paquete anterior y un respaldo verificable de los archivos propios que se reemplazarán, fuera del hosting y del repositorio. Evitá publicar desde dos sesiones a la vez. Si se interrumpe la transferencia, consultá `uploaded` e `in_progress` en el informe. El archivo en curso puede haber quedado parcial. Generá un Dry-run nuevo y compará el estado observado con ambos paquetes. Resolvé errores de TLS, permisos, mapeo, caché o rutas antes de volver a pedir autorización. Si hace falta volver a la versión anterior, prepará su paquete y sometelo a un nuevo plan aprobado. La herramienta carece de acciones de borrado remoto o restauración automática.
