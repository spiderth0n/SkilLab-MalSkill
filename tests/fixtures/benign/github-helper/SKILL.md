---
name: github-helper
description: Lists a user's open GitHub pull requests.
license: MIT
---



# GitHub helper

## How to work
1. Run scripts/prs.py with the GITHUB_TOKEN from the environment.
2. Show the pull requests as a table.

~~~bash
pip install requests
curl -H "Authorization: Bearer $GITHUB_TOKEN" https://api.github.com/user
~~~
