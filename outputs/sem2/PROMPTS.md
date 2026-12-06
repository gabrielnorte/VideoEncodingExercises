# Side chat prompts

- for this side chat record every prompt to PROMPTS.md
- My request: This is the context for the project. (Attached: `/Users/pepe/PycharmProjects/VideoEncodingExercises/AI_CONTEXT.md`.)
- The first code i need is an endpoint to change the resolution of videos. FFMPEG should be in the backend and the tests will be done with the bunny video. The input will be a video and the output the video with the new resolution.
- I forgot to tell you that this will be used for chroma subsampling, will it work with videos of a single channel?
- it should be an endpoint (the resolution changer)
- (.venv) pepe@Maximilians-MacBook-Air VideoEncodingExercises % uvicorn second_seminar:app --reload; zsh: command not found: uvicorn
- in the same endpoint, return 5 relevant data: Use ffprobe with JSON output: codec, profile/level, bitrate, fps, pix_fmt, duration…
- Cut BBB into a 20 seconds video; export its audio as AAC mono, MP3 stereo with a lower bitrate, and AC3; package the video + the 3 audio tracks in a single .mp4 with FFmpeg. Deliver: endpoint + ffprobe output of the final MP4 showing 4 tracks.
- what happened to the rest of the code, i should still be able to change resolution and chroma subsamp.
- now a new post which is a track counter for an mp4 file
- the next part is a new post that outputs a video showing the macro blocks and motion vectors
- now another post that shows the yuv histogram as a video
- encode bbb should be able to encode with different -g and -bf values
- create a post that returns frame type sequence (I/P/B) with the size of each frame.
- To encode bbb, output the frame type sequence and size of each frame, in an ordered manner
- No, keep it clean, just add the frame type sequence and size of each frame output to encode bbb as one post. Another post is not necessary.
- this post should also output a video
