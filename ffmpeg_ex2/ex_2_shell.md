# Build
sudo docker build -t practice1-ffmpeg -f ffmpeg/Dockerfile ffmpeg

# Run and save the output to a file (it also prints to the screen)
# Currently stored in ffmpeg_ex2 as "ffmpeg_version"
sudo docker run --rm practice1-ffmpeg ffmpeg -version | tee ffmpeg_version.txt