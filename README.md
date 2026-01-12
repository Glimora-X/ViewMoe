python3 script.py frames video/007.mp4 -s video/007.srt -o frames/ --add-subtitle --font-style impact

python3 script.py frames video/007.mp4 -s video/007.srt -o frames2/ \
    --add-subtitle --font-style impact --layout vertical


python3 script.py frames video/007.mp4 -s video/007.srt -o framesMona-SemiBold/ \
    --add-subtitle \
    --layout vertical \
   --font-path fonts/HFLittleStars-R-2.ttf \
    --font-style zcklti \
    --font-color black \
    --text-bg-color lightgray \
    --corner-radius 20 \
    --image-padding 20 \
    --text-area-height 200 \
    --stroke-width 0 \
    --no-shadow


python3 script.py frames video/007.mp4 -s video/007.srt -o framesMona-HFSharp/ \
    --add-subtitle \
    --layout vertical \
   --font-path fonts/Mona-SemiBold.ttf \
    --font-style zcklti \
    --font-color black \
    --text-bg-color lightgray \
    --corner-radius 20 \
    --image-padding 20 \
    --text-area-height 200 \
    --stroke-width 0 \
    --no-shadow