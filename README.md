# AJ-PLAY · Anime VOD

El panel privado de AJ-PLAY envía una solicitud cifrada por cliente. Este repositorio público no debe recibir el HTML del administrador, credenciales en claro ni archivos de prueba con cuentas reales.

## Preparación

1. En Asignaciones del panel local genera un secreto de 64 dígitos hexadecimales, guárdalo en un gestor de contraseñas y regístralo una sola vez como secreto de Actions con nombre `ANIME_MASTER`. Al abrir el panel vuelve a introducir el mismo valor. Cambiarlo exige volver a enviar las asignaciones.
2. Usa en el panel un token de GitHub limitado a este repositorio con Contents de lectura y escritura. Solo los administradores de confianza deben poder modificar el código y los flujos.
3. Selecciona un cliente con clave aleatoria generada por el panel y asigna de una a cuatro cuentas autorizadas. Si el panel no recuerda una contraseña, pega la URL get.php completa en la fila correspondiente. Usa HTTPS cuando el proveedor lo permita. En HTTP los datos de conexión viajan sin cifrar.
4. Guarda la asignación con publicación activada. Para repetir una publicación existente, usa Publicar asignación guardada. Comprueba la ejecución en Actions. Si hay errores revisa las credenciales y las categorías y vuelve a publicar. Para actualizar sin reasignar, ejecuta el flujo manualmente indicando el identificador completo de carpeta.
5. Instala la versión de Android con Anime por cliente. Usa la misma clave de cliente. La primera publicación y los cambios pueden tardar unos minutos por la caché de GitHub.

## Operación

Cada carpeta `clientes/<identificador>/` contiene solicitud.enc y Anime.enc. La identificación se calcula a partir de una clave aleatoria de cliente. El flujo procesa solicitudes pendientes de la rama main y publica el array JSON de AJ-PLAY protegido con AES-GCM. La app comprueba la revisión y la clave. Nunca recurre al catálogo común. Al guardar y publicar cero asignaciones se genera una lista vacía. Si una consulta falla, se marca error y no se publica una mezcla incompleta para ese cliente.

Primero se consulta get_vod_categories. Se compara únicamente category_name con Anime y Crunchyroll. Por cada identificador positivo seleccionado se solicita get_vod_streams con category_id obligatorio. Nunca se busca Anime ni Crunchyroll en los títulos y no existe descarga general de respaldo. Se excluyen categorías de animación general y series. Se conserva una ficha por título exacto, en orden alfabético, con las URLs distintas en orden de asignación recibido. La ficha incluye los datos disponibles en el listado VOD, sin llamadas adicionales por película.

No incluyas contraseñas en incidencias o registros. El historial de Git conserva las versiones cifradas. Antes de borrar un cliente publica su asignación vacía. Si necesitas invalidar enlaces conocidos, rota también las credenciales IPTV en el proveedor. Revocar la aplicación o borrar archivos no revoca enlaces ya entregados. Cada cliente que reproduce directamente puede acceder a los datos de sus propias cuentas. No compartas claves de cliente.

## Pruebas locales

Instala cryptography en un entorno de Python 3.12 y ejecuta `python -m unittest -v`. Las pruebas usan proveedores simulados.
