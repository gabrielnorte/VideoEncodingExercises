For P2, we have worked with a Github Agent working on the same repository and Claude for external changes.
Even though this GH had the advantage of being integrated with github, adapting the docker framework to the "main" branch was specially difficult for the AI, resulting in numerous amount of errors:

All of this is tackled in https://github.com/gabrielnorte/VideoEncodingExercises/tasks/40203436-9cba-4f4e-af00-42c1a937296b.
As highlighted by the agent, prompts like 
```
I'm getting this error curl -sS http://localhost:8000/video-capabilities | jq '.optional_for_s3.h265'

curl -sS -F file=@input.mp4
http://localhost:8000/encoding-ladder | tee ladder.json | jq true curl: (26) Failed to open/read local data from file/application
```

Were caused by the lack of .mp4 files in the repository, as they were ignored as specified in .gitignore and the agent couldn't create a placeholder .mp4 for testing. This made the AI create unnecesarily complex algorithms that took a really long time to process the ladder. After some fixing performed by Claude, the rest of the session was fine, but it was enough to observe that the agent was not providing perfect results, even with the whole repository at its disposal.

Claude was specially useful at reviewing the code changes the agent made, though we always had to intervene to check if everything was correct. Claude had limited access to the repository, so various iterations were needed to properly ensure that all the information was correct. This can be seen in "GithubIssue_PR" check, where Claude is prompted with the issue's description as it couldn't access it by default.

For the rest of exercises though, the agent successfully developed the provided tasks, and did create a functional front end in the first try, even with some small errors that were later fixed using Claude. 

All in all, a good balance of both AI agents is ideal for this type of work. Claude's power is matched really well with copilot's full acess to the repository, though errors can quickly develop into bigger problems if information is missing or is not treated accordingly. 