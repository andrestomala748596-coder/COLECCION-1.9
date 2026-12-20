# AJ-PLAY · Anime VOD

El panel privado de AJ-PLAY envía una solicitud cifrada por cliente. Este repositorio público no debe recibir el HTML del administrador, credenciales en claro ni archivos de prueba con cuentas reales.

## Preparación

1. Selecciona un cliente con clave aleatoria generada por el admin. Asigna hasta cuatro cuentas autorizadas y pulsa **Guardar asignación**. La integración usa el guardado existente. El envío a GitHub ocurre después del guardado correcto.
2. En el primer envío de cada sesión introduce un token limitado a este repositorio con Contents de lectura y escritura y el mismo secreto de 64 dígitos hexadecimales configurado en Actions como ANIME_MASTER. Para la primera instalación puedes generar y copiar el valor en esa ventana. Guárdalo en un gestor de contraseñas y en Actions antes de pulsar Enviar. No lo publiques en el código.
3. Si la contraseña de una cuenta no está disponible, el panel solicita su URL get.php completa. Las listas importadas se recuerdan en memoria durante la sesión. Usa HTTPS siempre que sea posible. En HTTP las credenciales viajan sin cifrar al proveedor.
4. Comprueba la ejecución en Actions. Para repetirla puedes usar Run workflow con el identificador de la carpeta de cliente. Sin identificador se procesan los envíos pendientes.
5. La app Android con Anime por cliente usa la clave del cliente y la ruta existente. La caché de GitHub puede tardar unos minutos en actualizarse.

## Archivos y secuencia

Bajo clientes/<identificador>/ se guarda solicitud.enc. La subcarpeta con el nombre del cliente distingue los archivos de trabajo. Dos clientes llamados David tienen identificadores distintos. En este repositorio público son visibles los nombres de las carpetas, el estado y las fechas, incluso en el historial. Usa alias y limita el acceso de escritura a administradores de confianza.

1. Se consulta player_api.php sin acción para leer user_info.exp_date. David/URLs.txt contiene una URL cifrada por línea, fecha UTC y estado. Una cuenta sin fecha declarada figura como SIN FECHA.
2. Se lee el TXT en orden y se omiten cuentas vencidas o inactivas. Cada cuenta activa consulta get_vod_categories. Solo se evalúa category_name para Anime y Crunchyroll. Se excluyen Series y Animación. Nunca se consulta get_vod_streams sin category_id positivo.
3. Se consulta get_vod_info por vod_id de cada película de esas categorías. Si falta una ficha se aprovecha la información del listado. Se guarda y confirma David/Lista-01.json.enc antes de iniciar la lista siguiente.
4. El archivo Anime.enc en la raíz del cliente contiene el JSON de AJ-PLAY cifrado para ese cliente, ordenado alfabéticamente y con las fuentes distintas de cada título exacto. Una asignación vacía genera un catálogo vacío. Si una lista falla se continúa con las demás y se indica el problema en Actions. Si todas fallan no se publica un nuevo catálogo.

No incluyas contraseñas en incidencias o registros. El historial de Git conserva las versiones cifradas. Antes de borrar un cliente publica su asignación vacía. Si necesitas invalidar enlaces conocidos, rota también las credenciales IPTV en el proveedor. Revocar la aplicación o borrar archivos no revoca enlaces ya entregados. Cada cliente que reproduce directamente puede acceder a los datos de sus propias cuentas. No compartas claves de cliente.

## Pruebas locales

Instala cryptography en un entorno de Python 3.12 y ejecuta `python -m unittest -v`. Las pruebas usan proveedores simulados.
