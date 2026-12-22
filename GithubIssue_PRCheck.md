The issue was created on Github and then solved by a Github Agent, the created PR was then checked and verified by Claude. Claude's review can be found as a comment on the PR: https://github.com/gabrielnorte/VideoEncodingExercises/pull/12

First prompt given to Claude:
```
Check the following pull request from the same repository https://github.com/gabrielnorte/VideoEncodingExercises/pull/11. Knowing that this pull request aims to solve the issue in the repository named "History of processing workflows", review the PR. To do so, verify functionalities with the "main" branch, and check that the pull request changes work as expected and fully solve the issue
```

The AI highlighted some critical issues regarding storage on restart, naming conventions and media-saving approach, therefore, we decided to close the PR and let the Github agent solve these issues, thus creating PR #11.

```
After review, the following issues were found

    Image entries are named processed-output-200. The HTTP status code leaks into the name, and there is no extension, so downloads have no .png. Name entries from the workflow plus a timestamp, with the extension taken from the media type.
    Slow on large responses. The middleware does body += chunk, which gets quadratically slower. The loop alone took 10 s for 50 MB and 46 s for 100 MB. On a real 35 MB response the request took 28.3 s against 23.7 s on main (one run each). /health stayed responsive (0.11 s worst case). Video endpoints have no upload limit, so large outputs are realistic. Using a bytearray fixes it, and writing to disk as the body streams would be better.
    History is lost on restart but its files stay. After a restart the list was empty and the file was still on disk, so orphaned outputs will pile up in the video_outputs volume. Clear the folder at startup, or rebuild the list from disk

The pull request should not be merged then, remove the PR and create another one with these issues fixed
```

With PR #11 created, Claude was prompted again:
```
The pull request has been updated, now check if https://github.com/gabrielnorte/VideoEncodingExercises/pull/12 solves the issues you highlighted.
Also, this is the full issue description: Due to the high loading times of some of the processing settings, the API might benefit from a tab with the history of outputs for each setting.
For instance, if the website processed the output for a "Change Video Chroma Only" and then processed another output for "Convert Codec", these two must appear in a history of generated outputs, available to download without having to process them again.
Up to 15 entries can be added to the history
```

The AI then reverified everything and only highlihted some minimal issues which we considered to be unnecessary for a proper build. This PR was then closed by merging the changes with main, and the site works fine.