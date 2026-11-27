# Changelog

## 1.0.1

- FTPS explícito sigue siendo el predeterminado. FTP sin cifrado requiere `--allow-insecure-ftp` además de `--protocol ftp`.
- La excepción emite una advertencia antes de conectar. Las pruebas cubren el bloqueo, la excepción y el protocolo predeterminado.

## 1.0.0

- Inventario local, verificación de rutas y exclusión de archivos sensibles o de desarrollo.
- Simulación por FTP o FTPS con comparación SHA-256 y autorización vinculada al plan.
- Transferencia selectiva con verificación HTTP e informe JSON.
