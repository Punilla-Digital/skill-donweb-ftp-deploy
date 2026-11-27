# Preparación y recuperación en DonWeb

## Destino

Consultá el acceso FTP en Mi Cuenta o en Ferozo. Registrá el host, puerto, protocolo, directorio visible por FTP y URL pública exacta. La guía de Web Hosting y WordPress Hosting describe FTPS explícito cuando el servidor exige TLS y `public_html` como raíz web. En esos planes, los dominios múltiples pueden compartir el contenido de esa raíz. Verificá el alcance en el servicio contratado y el mapeo de cada dominio antes de confirmar el destino. [Guía oficial de archivos y FTP](https://soporte.donweb.com/es/articles/15970801-web-hosting-y-wordpress-hosting-gestionar-archivos-por-ftp-y-desde-el-administrador-de-ferozo)

`www` puede ser un alias o un directorio distinto según el panel. Algunos usuarios FTP quedan confinados a su raíz y ven `/` como directorio web. Confirmá el mapeo con el panel y usá el PWD canónico absoluto. FTPS explícito es el predeterminado, valida el certificado y cifra control y datos. Si el servicio solo admite FTP en claro y se confirma la excepción, pasá `--protocol ftp --allow-insecure-ftp` tanto en Dry-run como en Deploy. Sin esa opción, FTP se bloquea antes del build y de la conexión. Con ella, el script advierte en stderr que las credenciales y los datos viajan en texto claro. Un fallo de FTPS detiene la conexión. El script necesita MLSD para distinguir archivos, directorios y tipos incompatibles.

## Artefacto

- Astro estático usa `dist` por defecto. Pasá `--output` si se configuró otro directorio y `--build` con el comando de producción al final del Dry-run. Seleccioná la variante aprobada del proyecto.
- Para HTML sin build, confirmá la carpeta de entrega con `--output`. Usá `--output .` para una raíz que ya contiene exclusivamente la entrega revisada.
- Para PHP pasá `--php --output PAQUETE` con `index.php`, código y dependencias de ejecución preparadas. Verificá versión, extensiones y configuración PHP en el panel. Gestioná configuración confidencial y base de datos mediante el procedimiento del proyecto. Un sitio SSR que requiere un proceso Node necesita un servicio de ejecución compatible.
- Usá `--expect` para rutas críticas y recursos conocidos. Los filtros detectan patrones comunes de desarrollo, backup y secretos. Revisá el inventario y el contenido del paquete antes de aprobarlo, incluidos archivos PHP, HTML, JavaScript generado y reglas `.htaccess`.
- Audit inspecciona el artefacto sin conexión. Dry-run puede ejecutar un build local, lista el destino y lee candidatos remotos por FTP. Deploy requiere una aprobación ligada al destinatario, contenido y estado observado. Cada reemplazo necesita su propia confirmación con `--replace RUTA`. En todos los modos guardá el JSON fuera del artefacto.
- Después de la transferencia se comprueban la portada, rutas esperadas, recursos estáticos, sitemap XML, robots y un 404 de prueba. Para recursos estáticos también se compara SHA-256. Si el hosting transforma los archivos, revisá las diferencias y documentá las verificaciones equivalentes.

## Recuperación

Conservá el paquete anterior y un respaldo verificable de los archivos propios que se reemplazarán, fuera del hosting y del repositorio. Evitá publicar desde dos sesiones a la vez. Si se interrumpe la transferencia, consultá `uploaded` e `in_progress` en el informe. El archivo en curso puede haber quedado parcial. Generá un Dry-run nuevo y compará el estado observado con ambos paquetes. Resolvé errores de TLS, permisos, mapeo, caché o rutas antes de volver a pedir autorización. Si hace falta volver a la versión anterior, prepará su paquete y sometelo a un nuevo plan aprobado. La herramienta carece de acciones de borrado remoto o restauración automática.
