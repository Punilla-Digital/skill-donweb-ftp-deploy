# donweb-ftp-deploy 1.1.0

Skill de Codex para auditar, simular y publicar releases web por FTP/FTPS. Requiere Python 3.11 o superior con biblioteca estándar y certificados de CA del sistema. El comando de build usa las herramientas del proyecto. El servidor FTP debe ofrecer MLSD y permitir leer los archivos que se comparan.

Para instalar desde un clon, verificá el tag con `git rev-parse v1.1.0^{commit}` y exportalo a un destino nuevo:

```bash
dest="$HOME/.agents/skills/donweb-ftp-deploy"
mkdir -p "$(dirname "$dest")" && mkdir "$dest" &&
  git archive v1.1.0 | tar -xf - -C "$dest"
```

Ejemplo de inventario para Astro desde la raíz de la skill:

```bash
python3 scripts/deploy.py audit --project "$SITE" --output dist --expect carta
```

Pasá rutas relativas sin barra final a `--expect`, por ejemplo `carta` o `carta/index.html`. Para Dry-run, completá las variables de destino con datos del panel. Cargá `DONWEB_FTP_USER` y `DONWEB_FTP_PASSWORD` por un mecanismo seguro fuera del repositorio.

```bash
python3 scripts/deploy.py dry-run --project "$SITE" --output dist --expect carta \
  --host "$FTP_HOST" --port "$FTP_PORT" --remote "$FTP_REMOTE" --url "$SITE_URL" \
  --build npm run build
```

Repetí el comando con `deploy` y `--approve ID` después de revisar el plan y recibir autorización explícita. Retirá `--build` y conservá cualquier opción `--replace` usada en el plan aprobado. Consultá [la guía operativa](references/donweb.md) y el [changelog](CHANGELOG.md).

## Operaciones FTPS verificadas

La skill se probó contra un hosting DonWeb real: FTPS explícito, TLS 1.3 con certificado y hostname validados, canal de datos `PROT P`, PWD/MLSD, descargas RETR, subida binaria STOR, comparación de tamaño/contenido/SHA-256 y limpieza controlada con DELE/RMD de un temporal creado por la propia prueba. La auditoría descargó tres archivos y verificó sus hashes; la prueba de escritura creó un directorio aleatorio, transfirió un archivo sintético, lo recuperó y lo retiró sin residuos.

Estas operaciones adicionales se ejecutaron mediante comandos FTP estándar sobre la misma conexión autenticada; no son subcomandos nuevos de `scripts/deploy.py`. Consultá [la guía de auditoría y prueba temporal](references/donweb.md). La prueba FTP no valida permisos ni capacidades de PHP-FPM.

## Protocolo

FTPS explícito es el predeterminado. Para un servicio que solo admita FTP sin cifrar, la excepción requiere `--protocol ftp --allow-insecure-ftp` en cada Dry-run y Deploy. Se emite una advertencia en stderr antes de conectar porque las credenciales y los datos se transmiten en texto claro. Si FTPS falla, la conexión se detiene.

## Validación

```bash
python3 -B -m unittest discover -s tests -v
python3 /ruta/a/skill-creator/scripts/quick_validate.py .
```
