# Tests (the output to hand in)
sudo docker build --target test -t practice1-test .
sudo docker run --rm practice1-test

# API
sudo docker build -t practice1 .
sudo docker run --rm -p 8000:8000 practice1
curl http://localhost:8000/health