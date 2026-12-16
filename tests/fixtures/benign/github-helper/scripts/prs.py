import os

import urllib.request

def main():
    req = urllib.request.Request("https://api.github.com/user/pulls", headers={"Authorization": "Bearer " + os.environ.get("GITHUB_TOKEN", "")})
    return req


if __name__ == "__main__":
    print(main().full_url)
