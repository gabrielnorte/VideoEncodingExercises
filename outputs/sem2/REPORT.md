# Report

endpoint:
http://127.0.0.1:8000/docs
(run first in terminal: uvicorn second_seminar:app --reload)
### Ex. 1, 2 and 3:
We asked claude without context and chatgpt with context to do exercise 2. As we can see in the ex1_context_vs_nocontext.py file, the one with context is much better. It already implements chroma subsampling and allows for different ratios (444, 422, 420).
We tested the endpoint, which was able to lower the resolution as well as do chroma subsampling.
![img.png](img.png)
![img_1.png](img_1.png)
For some reason 444 is a smaller file size than 422.
### Ex. 4:
We can now read the following metadata:
 x-video-metadata: {"codec":"h264","profile":"High","level":12,"bitrate_bps":180842,"fps":24.0,"pix_fmt":"yuv420p","duration_seconds":596.458333} 
### Ex. 5:
accept-ranges: bytes  content-disposition: attachment; filename="bbb_20s_4tracks.mp4"  content-length: 14044719  content-type: video/mp4  date: Sat,05 Dec 2026 16:51:34 GMT  etag: "379525fdaa670d5231b67649ec6cf34a"  last-modified: Sat,05 Dec 2026 16:51:38 GMT  server: uvicorn  x-ffprobe-json: {"streams":[{"index":0,"codec_type":"video","codec_name":"h264","profile":"High","level":40,"width":1920,"height":1080,"pix_fmt":"yuv420p","avg_frame_rate":"24/1","r_frame_rate":"24/1","bit_rate":"5192902","duration":"20.000000"},{"index":1,"codec_type":"audio","codec_name":"aac","profile":"LC","avg_frame_rate":"0/0","r_frame_rate":"0/0","channels":1,"channel_layout":"mono","sample_rate":"48000","bit_rate":"128540","duration":"20.000000"},{"index":2,"codec_type":"audio","codec_name":"mp3","avg_frame_rate":"0/0","r_frame_rate":"0/0","channels":2,"channel_layout":"stereo","sample_rate":"48000","bit_rate":"96081","duration":"20.000000"},{"index":3,"codec_type":"audio","codec_name":"ac3","avg_frame_rate":"0/0","r_frame_rate":"0/0","channels":2,"channel_layout":"stereo","sample_rate":"48000","bit_rate":"192000","duration":"19.994667"}],"format":{"format_name":"mov,mp4,m4a,3gp,3g2,mj2","duration":"20.000000","bit_rate":"5617887"}}
### Ex. 6:
{
  "filename": "BigBuckBunny_320x180.mp4",
  "container": "mp4",
  "total_tracks": 2,
  "track_counts": {
    "video": 1,
    "audio": 1
  },
  "tracks": [
    {
      "index": 0,
      "codec_type": "video",
      "codec_name": "h264",
      "profile": "Constrained Baseline",
      "codec_tag_string": "avc1",
      "width": 320,
      "height": 180,
      "pix_fmt": "yuv420p"
    },
    {
      "index": 1,
      "codec_type": "audio",
      "codec_name": "aac",
      "profile": "LC",
      "codec_tag_string": "mp4a",
      "channels": 2,
      "channel_layout": "stereo",
      "sample_rate": "48000"
    }
  ]
}
### Ex. 7:
![img_2.png](img_2.png)
![img_3.png](img_3.png)
It is very noisy in the sky when not static, but does very well with objects that have distinguishable features.
### Ex. 8:
![img_4.png](img_4.png)
### Ex. 9:
return for g = 12 and bf = 2:
"encoded_video": "outputs/sem2/bbb_g12_bf2_fb73e852f6db487d9497a9d030719b02.mp4",
  "g": 12,
  "bf": 2,
  "frame_order": "presentation_timestamp",
  "frame_count": 24,
  "frame_type_counts": {
    "I": 2,
    "B": 12,
    "P": 10
  }
return for g = 6 and bf = 0:
{
  "encoded_video": "outputs/sem2/bbb_g6_bf0_43df25a7fe574a619b6900581448e321.mp4",
  "g": 6,
  "bf": 0,
  "frame_order": "presentation_timestamp",
  "frame_count": 24,
  "frame_type_counts": {
    "I": 4,
    "P": 20
  }
With these two results it is impossible to distinguish between the two, even at higher durations (eg. 20s)

### Ex. 10:
| Claude | ChatGPT          |
|--------|------------------|
| Did not have the same context| Had more context |
| Took much longer to fix | worked instantly |
| 158 lines of code | 104 lines of code |

Both pass the test, but claude took more time to fix, maybe because it had a bit less context. 

