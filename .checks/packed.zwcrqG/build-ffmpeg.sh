set -e
cd ffmpeg-9.0.2
./configure --disable-everything --disable-programs --enable-ffmpeg --disable-shared --enable-static --disable-autodetect --disable-doc --disable-debug --disable-network --enable-videotoolbox --enable-protocol=file,pipe --enable-indev=lavfi --enable-demuxer=rawvideo,wrapped_avframe --enable-parser=h264 --enable-decoder=rawvideo,wrapped_avframe --enable-encoder=h264_videotoolbox,mjpeg --enable-muxer=mov,image2pipe --enable-filter=color,scale,format,null,fps,setpts
make -j8 ffmpeg
