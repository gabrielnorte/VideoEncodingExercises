# Report

endpoint:
http://127.0.0.1:8000/docs
(run first in terminal: uvicorn second_seminar:app --reload)


### Ex. 1:

![img.png](img.png)

It builds upon the seminar 2 endpoint and adds new posts as seen by the image.

### Ex. 2: 

ffprobe -v error \
  -show_entries stream=codec_type,codec_name,profile \
  -of default=noprint_wrappers=1 \
  "converted_h265_0cedb427e72448c888873a83186c348f.mp4"
codec_name=hevc
profile=Main
codec_type=video
codec_name=aac
profile=LC
codec_type=audio

It passed the tests to see if it had managed to change codec. There were several necessary fixes.
The first one was that the agent decided by itself to return a zip containing 4 videos with the 4 different codecs instead of giving the user the option.
The second one was that it tried to packet the vp8 encoded video into an mp4 container, which is not compatible. Though that was also an error on our side since we asked it to.

### Ex. 3:

| Codec | Container | File size | Encode time | Mean VMAF |
|---|---|---:|---:|---:|
| VP8 | Matroska | 2,343,982 bytes | 15.578 s | 34.640 |
| VP9 | MP4 | 6,492,345 bytes | 30.416 s | 94.584 |
| H.265 | MP4 | 4,722,604 bytes | 23.159 s | 93.278 |
| AV1 | MP4 | 5,110,708 bytes | 11.210 s | 94.467 |

For some reason the vp8 fared very bad, its VMAF score is very low. H.265, AV1 and VP9 all score quite high, while AV1 is the fastest encoding and H.265 has the lowest file size. VP9 looses in both of those aspects. This means that AV1 makes more sense for online encodings, while for storage H.265 may be a better alternative.


### AI page: 

In our case we are reluctant to work with too much AI. In the case of the seminars done in this course, we think there was too much allowed use.
We know that nowadays it is an important part of work culture, but when it comes to university it is still important to understand the concepts and code.
In this way one can still learn to understand code with different libraries. Only then, do we think that one can actually work faster.
In a real job we would follow a similar philosophy, as we would not feel good delivering something that we have no idea how it was implemented.
Of course as said it would still be necessary. There are some important checks it can do and for testing it is amazing. It is very good at finding errors.
So to sum up we would use it for testing and also as a bystander for coding. 