---
name: limpiar-grabaciones
description: Use when local screen recordings need inspection and cleanup with FFmpeg, including browser UI, capture borders, temporal trims, or manual crops while preserving useful content and audio.
---

# Limpiar grabaciones de negocios

Usá esta skill cuando el usuario entregue uno o varios videos locales y pida versiones limpias. El resultado debe ser reproducible, conservador y revisable: nunca adivines un encuadre ni cortes un segundo fijo.

## Flujo obligatorio

1. Confirmá que `ffmpeg` y `ffprobe` están disponibles.
2. Ejecutá la inspección:

   ```powershell
   python scripts/limpiar_grabaciones.py inspect --input "C:\ruta\grabacion.mp4"
   ```

   `--input` también acepta carpetas y descubre videos comunes de forma recursiva. La inspección guarda `editados/revision/<nombre>/metadata.json` y fotogramas PNG al inicio, en varios porcentajes y al final.
3. Revisá esos fotogramas. Identificá pestañas, barra de direcciones, controles, bordes, escritorio y pantallas ajenas. Si una interfaz aparece en el medio, ubicá el intervalo exacto; no lo elimines si también contiene información útil sin consultar al usuario mostrando el tiempo.
4. Procesá con recortes explícitos. `--crop x:y:w:h` recorta una zona espacial y `--start/--end` o `--keep inicio:fin` conserva intervalos temporales. `--keep` puede repetirse para quitar una intrusión intermedia manteniendo los segmentos útiles.

   ```powershell
   python scripts/limpiar_grabaciones.py process --input "C:\ruta\grabacion.mp4" --crop 0:80:1920:1000 --start 1.2 --end 48.7
   python scripts/limpiar_grabaciones.py process --input "C:\ruta\grabacion.mp4" --keep 0:32.4 --keep 35.1:58.0
   ```

   Si no se indican cambios, conserva todo el tiempo y el encuadre; aun así normaliza al formato de entrega solicitado. Las salidas quedan en `editados/<nombre>-limpio.mp4`, salvo `--output-dir`.
5. El modo `process` verifica reproducción mediante `ffprobe`, dimensiones válidas, duración y audio cuando existía, y extrae fotogramas de revisión en `editados/revision/<nombre>-limpio/`.
6. Entregá un resumen por archivo: original, salida, dimensiones/duración/FPS, recorte espacial, segmentos conservados y si se conservó audio. Si no se pudo decidir un corte, informá el tiempo exacto y pedí revisión; no inventes una edición.

## Reglas de salida

- Conservá originales y nunca sobrescribas una salida existente; el script agrega un sufijo numerado si hace falta.
- Exportá MP4 H.264, `yuv420p`, `-movflags +faststart` y AAC solo cuando hay audio.
- Conservá la proporción resultante del recorte, sin estirar ni agregar bandas. No conviertas a 9:16.
- No agregues música, subtítulos, efectos, logos ni elementos generados.
- Pasá rutas como argumentos separados; el script maneja espacios y caracteres especiales.

## Dependencias

No requiere paquetes Python de terceros. Requiere `ffmpeg` y `ffprobe` en `PATH` (o `--ffmpeg` y `--ffprobe` con rutas explícitas).

## Errores frecuentes

- Una barra o pestaña presente solo al inicio requiere `--start`, no un recorte espacial global.
- Una interfaz breve en el medio requiere `--keep` o un recorte espacial que mantenga continuidad; no uses un segundo fijo para todos los archivos.
- Si el audio desaparece, detené la entrega y revisá el informe de ffprobe.
