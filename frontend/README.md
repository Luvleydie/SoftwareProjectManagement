# Interfaz de Better Call Saul

Aplicación React, TypeScript y Vite para los trámites mexicanos de Better Call Saul. La versión con cuentas guarda fotos, trámites, lecturas y conversaciones a través de FastAPI. El servidor local está en el puerto 5173 y reenvía /api al backend en el 8000.

Desde la carpeta del proyecto ejecuta `iniciar.cmd`. En **Documentos → Probar con ejemplos** puedes analizar tres imágenes ficticias y revisar sus resultados. En **Configuración** puedes descargar el manual ilustrado.

Para trabajar solo con el frontend, ejecuta estos comandos en esta carpeta.

```sh
npm ci
npm run dev
npm test
npm run build
```

`VITE_DATA_MODE=demo` activa los datos de demostración en memoria. La aplicación con cuentas utiliza el proveedor Gemini u OpenAI configurado en el servidor. Las claves se leen desde `backend/.env`.

`node scripts/verify-mvp.mjs` comprueba los recorridos del navegador con una base temporal y un proveedor de prueba. [Instalación y comprobación con Gemini real](../README.md).
