# Prompt list (using Claude Sonnet 5.5)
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