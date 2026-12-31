# screen-recording-cleaner

Inspecciona, recorta y limpia grabaciones de pantalla con FFmpeg.

## Uso

Requiere Python 3.9 o superior, `ffmpeg` y `ffprobe` en PATH. Con el asistente, pedí: «Inspeccioná esta grabación y proponé recortes sin modificar el original».

## Instalación en asistentes

Copiá esta carpeta completa a la carpeta de skills de tu proyecto: `.agents/skills/screen-recording-cleaner/` para Codex o `.claude/skills/screen-recording-cleaner/` para Claude Code. Conservá las carpetas de referencias y scripts. La invocación y compatibilidad dependen de la versión del asistente y aún no se validaron integralmente.

## Alcance y estado

Probado con un video sintético con audio y un recorte espacial y temporal. Revisá visualmente el resultado antes de compartirlo.

## Licencia

MIT. Ver [LICENSE](LICENSE).
