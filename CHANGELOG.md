# Changelog

## 1.1.0

- Documenta el flujo de auditoría FTPS de sólo lectura con PWD, MLSD, RETR y verificación SHA-256.
- Añade un procedimiento autorizado de prueba temporal de escritura con MKD, STOR, RETR, DELE y RMD, sin sobrescritura ni borrado recursivo.
- Distingue expresamente los permisos FTP de las capacidades efectivas de PHP-FPM.
- Registra la validación real en DonWeb: FTPS explícito, TLS 1.3, PROT P, descarga íntegra y prueba de escritura/limpieza sin residuos.
- Aclara que estas operaciones adicionales usan comandos FTP estándar sobre la conexión y no son subcomandos CLI nuevos de deploy.py.

## 1.0.1

- FTPS explícito sigue siendo el predeterminado. FTP sin cifrado requiere `--allow-insecure-ftp` además de `--protocol ftp`.
- La excepción emite una advertencia en stderr antes de conectar. Las pruebas cubren el bloqueo, la excepción y el protocolo predeterminado.

## 1.0.0

- Inventario local, verificación de rutas y exclusión de archivos sensibles o de desarrollo.
- Simulación por FTP o FTPS con comparación SHA-256 y autorización vinculada al plan.
- Transferencia selectiva con verificación HTTP e informe JSON.
