# Vídeos por nervo

Cada exame tem um vídeo `<estudo_id>.mp4` (por exemplo `mediano_motor.mp4`). O app mostra o vídeo na ficha do nervo quando o arquivo está nesta pasta, em `assistente/videos` ou na pasta da variável `NEUROPLUS_PASTA_VIDEOS`.

Os mp4 não entram no repositório porque são grandes. Para gerar de novo:

    python gerar_videos.py mediano_motor ulnar_motor   (só esses)
    python gerar_videos.py                             (todos)

Precisa de Pillow, ffmpeg e piper-tts, com a voz em português em `.producao/voz/` e as fotos do aparelho em `.producao/`.
