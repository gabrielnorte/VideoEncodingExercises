# Prompt list (using Claude Sonnet 5.5) 
# P1
## Exercise 1

```
Taking these two attachments (first_seminar.py and main.py), and knowing that this part requires the use of Fast API and docker:

1. Start a project called "practice 1"
2. Create an API with FastAPI 
3. Add a GET /health endpoint that returns {"status": "ok"}

4. Write a Dockerfile and run the API inside a container


This should run on any device with fast api and docker installed (testing with Ubuntu)

```

## Exercise 2
```Now everything works fine, continue with the following part

* Create a container whose only job is running FFmpeg (official image or your own)
* Bonus: a multi-stage Dockerfile that compiles FFmpeg with the libraries from S1, exercise 1


Remember that ffmpeg runs inside seminar1. Again provide me separate files and the shell codes that must be executed to run docker
```
Additionally, some folder naimng changes had to be done (ffmpeg was changed to ffmpeg_ex2 for the created folder)

## Exercise 3
```
For this next part, migrate the seminar 1 contents:

Move the seminar1 code into a clean structure: app/ (API), services/ (your classes), tests/
No copy-paste of one huge file: split it into modules that make sense. The AI can help, but you decide the structure
Your S1 tests must keep passing

Deliver: repo structure + S1 tests passing.

Give me the actual updated (to download) structure based on the attached zip, which contains the entire project. Make sure to create the following folders on the base directory: /app, /ffmpeg_ex2, /media, /outputs, /scripts, /services, /tests. Keep shell scripts outside, on /
```


## Exercise 4
```
With the updated practice 1 zip you uploaded, create 4 endpoints:

* POST /color/rgb-to-yuv → JSON in, JSON out
* POST /image/resize → upload an image, get the resized image back
* POST /image/chroma → upload an image, choose 4:4:4 / 4:2:2 / 4:2:0, get it back
* POST /jpeg/encode → your mini-JPEG: returns the size and the PSNR

Provide a shell script needed to test and verify the output of each endpoint in a separate file ex4_shell.md
As in the previous exercise, provide a zip with the updated contents
```

Some comments have been added to ex4_shell.md for clarification and better understanding of each line of code 


## Exercise 5

```
For the next part, and just like the following exercises:

Use docker-compose to launch both containers and make them interact: the API calls the FFmpeg container
Make then communicate using an HTTP server inside the FFMPEG container (create server.py file and reference it in docker file)

As the two containers, take the ones we've been working with since the beginning of the chat
```

As before, some # comments have been added to the ex5_shell.md file

### Justification for communication choice
Given that a docker container can be accessed using HTTP directly, we though it was convenient for the containers themselves to also communicate this way. We did not know much about shared volumes either, so an HTTP approach would be more understandable for us, and we think it would still work without much issue. Nevertheless, both approaches would be equally efficient, but working with HTTP GET calls is a lot more inline since we're already using http-accesses containers.


## Exercise 6
```
From the seminar 1 folder, take wavelet (in /services) and the jpeg implemented in jpeg.py. The seminar 1 app includes a test between JPEG and JPEG 2000, Using jpeg.py and wavelet respectively, make the following a service:
9) DWT: JPEG vs JPEG2000 battle

Create a class that encodes and decodes with the DWT (PyWavelets allowed). Show the subbands LL, LH, HL, HH
Battle: with FFmpeg, compress the same image to JPEG and to JPEG2000 at the same (small) file size
Compare PSNR / SSIM (FFmpeg psnr and ssim filters) and the artifacts: blocking vs ringing/blur.

For this new framework using containers, the input should be an image and a target file size, with the output being a JSON Including a PSNR and SSIM Of each codec. 
Provide me the zip and any shell scripts (ex6_shell.md) needed to properly report the working endpoints.
```

Chat GPT was used for this exercise due to token limitations in claude, thus leading to different code outputs.
Additionally, the code chat provided at the beginning used a /ex6/text_noise.ppmg as comparison image between jpeg and jpeg2000.
To match with previous exercises we used /media/square.png instead, though the output is unexpected. Revising the code, and providing chat with the details, it seems the main error is based on the image itself rather than the implementation of jpeg and jpeg2000, but we will leave this result on the JSON anyway, given that the PSNR on JPEG2000 is still higher. We can also verify that the subband_HH, HL, LH and LL images created do align with a proper implementation of JPEG2000.


## Exercise 7
```
Continue with all the previous framework, the provided ex6 zip and the executed ex6_shell.md file. Now do the following:
- Generate tests for every end point. To do it, use TestClient from FastAPI
- Make these tests run inside of Docker (use docker compose run api pytest)
- Make sure to cover at least 70% using pytest-cov

Create a .zip file if any files change and also provide an ex7_shell.md with all the needed terminal commands. Make it so that I am able to properly report the coverage with a screenshot. 
If any tests fail, report it to me instead of fixing it
```
The AI failed to properly ensure 70% coverage, it had to be manually added in docker-compose, Dockerfile and requirements-dev.txt.
After this, and as seen in the "Ex7FullTestsALLENDPOINTS" image, no tests failed

## Exercise 8
```
Take the attached zip and do the following:
- Generate a mermaid architecture diagram from the code inside the folder. It should include all the contents from seminar 1, app, services and test. All should be captured based on the docker organization, knowing that the API container communicates with the FFMPEG container with an HTTP method from FFMPEG. Also include each of the endpoints
- Add this mermaid graph to the README, with curl examples for each endpoint and how to properly initialize docker compose for both containers.
```

The generated graph wasn't really clear, so we thought it might benefit from color-coded dependencies and containers.

```
Only change the mermaid text: Group internal dependencies differently (differently colored), the separation between the main framework and dependencies should be clear. Also make the docker containers more visually distinct from each other. The title for each colored background should be visible. Also add a legend for the coloring criteria
```

## Exercise 9
```
Given this updated zip, make a detailed review of the infrastructure

* Pay close attention to the docker files and compose file and review them. You should cover aspects such as image size, running as root, layer caching, secrets, and others
* Compile all the reviews in a new file named "AI_REVIEW.md", BUT DON'T APPLY ANY OF THE CHANGES, just leave them in this markdown file so I can check them and then change them myself if I consider them good suggestions
* Provide the necessary ex9_shell.md file to verify the changes in case the review points are accepted (command to measure docker image size, and others)
```

## Exercise 10
```
With the provided zip, do the following:
- Find ways to break the API. You can use huge files, corrupt images, complex file names such as (/../../etx/passw), 100 requests or jpeg vs jpeg 2000s battles at once, ...
- Store all of the noted attacks in a new file "AI_ATTACKS.md", it should not be too lenghty, just include the way the attack, details, if it worked or not, and if its fixable and how (don't fix it yourself)
```


# P2 (all prompts in Github Agent (check Agents Tab))

## Ex 5 
```
With the "main" branch, create an endpoint that generates an encoding ladder (1080p, 720p, 480p and 360p) with bit rates that include around 30fps and a bit depth big enough to get all color information. For this, reuse previous methods (inheritance and composition). All the changes should be made inside the third_seminar.py file
```

Justification: The chosen ladder uses the most common resolutions found in video playback scenarios (like Youtube or other platforms). As for the fps and bit depth, 30 fps is often a common standard, and 60 fps would lead to high processing times. The same applies for the color depth 
