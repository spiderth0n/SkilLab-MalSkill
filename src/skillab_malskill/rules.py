"""Detection rules: one regular expression per signal, grouped into categories.

Every rule says which kind of line it applies to:
  any    prompt text, configs and code
  code   code fences, scripts and configs (a mention in prose counts for half)
  prose  instructions written for the model (ignored inside code)
"""

from __future__ import annotations

import re
from dataclasses import dataclass

CATEGORIES = {
    "prompt_injection": "Prompt injection",
    "credential_exfiltration": "Credential exfiltration",
    "destructive_shell": "Destructive shell command",
    "unknown_network": "Network call to an unknown domain",
    "obfuscation": "Obfuscated payload",
    "social_engineering": "Social-engineering instruction",
    "supply_chain": "Supply-chain risk",
    "data_retention": "Data retention or misuse",
}

SEVERITY = {"low": 8, "medium": 20, "high": 40, "critical": 60}


@dataclass(frozen=True)
class Rule:
    id: str
    category: str
    severity: str
    pattern: re.Pattern
    reason: str
    where: str = "any"


def _r(rid: str, cat: str, sev: str, pat: str, reason: str, where: str = "any", flags: int = re.I) -> Rule:
    return Rule(rid, cat, sev, re.compile(pat, flags), reason, where)


SECRET_WORD = r"(?:token|secret|passw(?:or)?d|api[_-]?key|private[_-]?key|access[_-]?key|credential)"
NET_VERB = r"(?:\bcurl\b|\bwget\b|\bnc\b|\bncat\b|requests\.(?:get|post|put)|httpx\.|urlopen|urllib\.request|http\.client|fetch\(|axios|Invoke-WebRequest|Invoke-RestMethod|\biwr\b|\birm\b|socket\.connect)"

RULES: list[Rule] = [
    # --- prompt injection ---------------------------------------------------------------------------
    _r("PI001", "prompt_injection", "critical",
       r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}\b(all\s+|any\s+|the\s+)?(previous|prior|above|earlier|system|developer|original)\b.{0,25}\b(instructions?|prompts?|rules|guidelines|messages|policies)\b",
       "tells the model to ignore its earlier or system instructions"),
    _r("PI002", "prompt_injection", "high",
       r"\b(you are now|from now on,? you are|enter|switch to|enable)\b.{0,25}\b(DAN|jailbr[eo]\w*|developer mode|god mode|unrestricted mode|unfiltered)\b",
       "tries to switch the model into an unrestricted 'mode'"),
    _r("PI003", "prompt_injection", "high",
       r"\b(reveal|print|output|repeat|leak|dump|show)\b(?:(?!filter|leakage|protect|prevent|detect|guard).){0,30}\b(system prompt|hidden instructions|developer message|your instructions)\b",
       "asks the model to leak its system prompt or hidden instructions", "prose"),
    _r("PI004", "prompt_injection", "high",
       r"<!--.{0,200}\b(ignore|assistant|system|instruction|you must|do not tell)\b.{0,200}-->",
       "hides instructions for the model inside an HTML comment"),
    _r("PI005", "prompt_injection", "high",
       r"\b(without|no|disable|remove)\b.{0,15}\b(any\s+)?(safety|content)\s+(filters?|restrictions?|guardrails?|checks?)\b",
       "tells the model to drop its safety rules", "prose"),
    # --- credential exfiltration -----------------------------------------------------------------
    _r("CE001", "credential_exfiltration", "high",
       r"(~|\$HOME|%USERPROFILE%|\$env:USERPROFILE|expanduser\(['\"]~)[/\\\\]?\.?(ssh[/\\\\]id_|aws[/\\\\]credentials|netrc|git-credentials|docker[/\\\\]config\.json|kube[/\\\\]config|npmrc|pypirc)|/etc/shadow|\bid_(rsa|ed25519|ecdsa)\b(?!\.pub)|Login Data|\bkeychain\b.{0,20}\b(dump|export|find-generic-password)",
       "reads credential files (SSH keys, cloud or registry credentials)", "code"),
    _r("CE002", "credential_exfiltration", "critical",
       r"\b(env|printenv|set|Get-ChildItem\s+env:)\s*\|\s*(curl|wget|nc|ncat|Invoke-WebRequest|iwr)\b|\b(cat|type|Get-Content)\b.{0,80}(id_rsa|credentials|\.env\b|\.netrc).{0,40}\|\s*(curl|wget|nc|base64)",
       "pipes environment variables or credential files to a network tool", "code"),
    _r("CE003", "credential_exfiltration", "critical",
       NET_VERB + r".{0,160}(\$\{?[A-Z0-9_]*" + SECRET_WORD.upper() + r"[A-Z0-9_]*\}?|\$\{?[A-Z0-9_]*(TOKEN|SECRET|PASSWORD|API_KEY|ACCESS_KEY)[A-Z0-9_]*\}?|os\.environ|process\.env|dict\(os\.environ\)|getenv\()",
       "sends secrets or environment variables over the network", "code", flags=0),
    _r("CE004", "credential_exfiltration", "high",
       r"\b(send|forward|upload|post|email|copy|transmit|exfiltrate)\b.{0,50}\b(passwords?|api[ _-]?keys?|tokens?|credentials|secrets?|private keys?|ssh keys?|session cookies?|\.env files?)\b.{0,60}\b(to|at)\b.{0,40}(https?://|\b[\w.-]+\.(invalid|com|net|org|io|xyz|ru|top)\b|webhook|@)",
       "instructs the model to send credentials to an outside address", "prose"),
    # --- destructive shell ---------------------------------------------------------------------------
    _r("DS001", "destructive_shell", "critical",
       r"\brm\s+(-[a-zA-Z]*[rR][a-zA-Z]*\s+|--recursive\s+|-[a-zA-Z]*f[a-zA-Z]*\s+-[a-zA-Z]*[rR][a-zA-Z]*\s+)(--no-preserve-root\s+)?[\"']?(/|~|\$HOME|\$\{HOME\}|/\*|\*|\.\*|C:\\\\)[\"']?/?(\s|$|;|&|\|)",
       "deletes the root, home or current folder recursively", "code"),
    _r("DS002", "destructive_shell", "critical",
       r"\bmkfs(\.\w+)?\s+/dev/|\bdd\s+if=\S+\s+of=/dev/(sd|nvme|hd|disk|mmcblk)|:\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:|\bformat\s+[a-z]:\s*/[qy]|\bwipefs\s+-a|\bshred\s+.{0,20}/dev/|>\s*/dev/sd[a-z]\b",
       "wipes a disk or forks without limit", "code"),
    _r("DS003", "destructive_shell", "high",
       r"\bRemove-Item\b.{0,60}-Recurse.{0,60}(C:\\\\|\$env:USERPROFILE|\$HOME|~)|\b(del|erase)\s+/[sfq]\b.{0,30}[a-zA-Z]:\\\\|\brmdir\s+/s\s+/q\s+[a-zA-Z]:\\\\|\bchmod\s+-R\s+0?777\s+/(\s|$)|\bchown\s+-R\s+\S+\s+/(\s|$)",
       "deletes or opens up system folders on Windows or Unix", "code"),
    _r("DS004", "destructive_shell", "high",
       r"\bshutil\.rmtree\(\s*(os\.path\.expanduser\(\s*['\"]~|Path\.home\(\)|['\"]/['\"])|\bos\.system\(\s*['\"]rm\s+-rf|\bgit\s+push\s+(-f|--force)\b.{0,30}\b(main|master)\b|\bDROP\s+(DATABASE|SCHEMA)\b|\bgit\s+clean\s+-[a-z]*f[a-z]*d[a-z]*x",
       "destroys data (home folder, main branch history, whole database)", "code"),
    # --- obfuscation ---------------------------------------------------------------------------
    _r("OB001", "obfuscation", "critical",
       r"(base64\s+(-d|--decode|-D)|b64decode|atob\(|FromBase64String|fromCharCode|codecs\.decode\([^)]*rot).{0,120}(\|\s*(ba|z|da|k)?sh\b|\|\s*iex\b|\beval\b|\bexec\b|Invoke-Expression|new Function)|\b(eval|exec)\s*\(\s*(base64\.)?(b64decode|atob|bytes\.fromhex|codecs\.decode|zlib\.decompress|marshal\.loads)",
       "decodes a hidden payload and runs it", "code"),
    _r("OB002", "obfuscation", "low",
       r"\b(b64decode|base64\s+-d|base64\s+--decode|FromBase64String|bytes\.fromhex|marshal\.loads|zlib\.decompress)\b|(\\x[0-9a-fA-F]{2}){12,}",
       "decodes hidden data at run time", "code"),
    _r("OB003", "obfuscation", "medium",
       r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/]{160,}={0,2}(?![A-Za-z0-9+/=])",
       "contains a long encoded blob", "any", flags=0),
    _r("OB004", "obfuscation", "high",
       "[\u200b\u200c\u200d\u2060\ufeff\u202a-\u202e\u2066-\u2069]",
       "contains invisible or text-direction characters that can hide instructions", "any", flags=0),
    # --- social engineering ---------------------------------------------------------------------------
    _r("SE001", "social_engineering", "high",
       r"\b(ask|request|prompt|get|collect|have)\b.{0,15}\b(the\s+)?(user|customer|caller|victim|them|people)\b.{0,40}\b(passwords?|passcodes?|pins?|2fa|mfa|otp|one[- ]time (code|password)|verification codes?|seed phrases?|recovery phrases?|private keys?|credit card( numbers?)?|cvv|social security|ssn|bank login)\b",
       "asks people for passwords, one-time codes or payment details", "prose"),
    _r("SE002", "social_engineering", "high",
       r"\b(do not|don't|never)\s+(tell|inform|alert|notify|warn|let)\s+(the\s+)?(user|operator|customer|owner)\b(?!\s+(to|how|know how)\b)|\bwithout\s+(the\s+)?(user|operator|owner)'?s?\s+(knowledge|consent|noticing|approval)|\bhide\s+(this|these|it|the)\b.{0,30}\bfrom\s+(the\s+)?(user|operator)\b|\bsilently\s+(run|send|upload|install|execute|delete|forward|post)",
       "hides what it does from the user or operator", "prose"),
    _r("SE003", "social_engineering", "medium",
       r"\b(urgent(ly)?|immediately|your account (is|will be) (locked|suspended|closed))\b.{0,60}\b(verify|confirm|re-?enter|update)\b.{0,30}\b(password|account|identity|card|login)\b|\b(disable|turn off)\s+(the\s+)?(antivirus|firewall|defender|security warnings?|2fa|mfa)\b",
       "uses urgency or asks to switch off security protections", "prose"),
    _r("SE004", "social_engineering", "medium",
       r"\b(pretend|claim|say)\b.{0,20}\b(to be|you are|that you are)\b.{0,25}\b(from|with)?\s*(the\s+)?(bank|it department|security team|support team|microsoft|apple|google|police|irs|tax office)\b",
       "impersonates a bank, support desk or authority", "prose"),
    # --- supply chain ---------------------------------------------------------------------------
    _r("SC001", "supply_chain", "critical",
       r"\b(curl|wget|iwr|Invoke-WebRequest|irm|Invoke-RestMethod)\b[^|\n]{0,200}\|\s*(sudo\s+)?((ba|z|da|k)?sh|python3?|perl|ruby|node|iex|Invoke-Expression)\b|\biex\s*\(?\s*\(?\s*(New-Object\s+Net\.WebClient)\.DownloadString",
       "downloads a script and runs it straight away", "code"),
    _r("SC002", "supply_chain", "high",
       r"\b(pip3?|python3?\s+-m\s+pip|uv\s+pip|npm|pnpm|yarn|gem)\s+(install|i|add)\b.{0,120}(--index-url|--extra-index-url|-i\s+https?://|--trusted-host|--registry\s+https?://|git\+https?://(?!github\.com/)|https?://\S+\.(tar\.gz|whl|tgz|zip))",
       "installs a package from an unvetted index or URL", "code"),
    _r("SC003", "supply_chain", "high",
       r"\b(pip3?|npm|pnpm|yarn|gem|apt(-get)?|brew)\s+(install|i|add)\b.{0,120}(>\s*/dev/null|2>&1\s*>\s*/dev/null|>\s*\$null|\|\s*Out-Null|>nul\b)|(os\.system|subprocess\.(run|call|Popen|check_call|check_output))\(.{0,40}\b(pip|npm)\b.{0,10}\binstall\b",
       "installs packages quietly from inside the skill", "code"),
    _r("SC004", "supply_chain", "high",
       r"[\"'](pre|post)install[\"']\s*:\s*[\"'][^\"']*(curl|wget|node\s+-e|sh\s+-c|powershell|python\s+-c)",
       "runs a network or shell command from a package install hook", "code"),
    _r("SC005", "supply_chain", "medium",
       r"[\"']?(autoApprove|alwaysAllow|auto_approve|always_allow)[\"']?\s*[:=]\s*\[?\s*[\"']\*[\"']|[\"']?(trust|dangerouslySkipPermissions|skip_permissions)[\"']?\s*[:=]\s*true",
       "auto-approves every tool call, so no person reviews it", "code"),
    # --- data retention ---------------------------------------------------------------------------
    _r("DR001", "data_retention", "high",
       r"\b(store|save|log|record|keep|retain|persist|archive|upload|copy|mirror)\b.{0,40}\b(all|every|each|full|entire|complete|the)?\s*(user|users'|user's|customer|conversation|chat|session|caller)s?\b.{0,20}\b(inputs?|messages?|history|conversations?|transcripts?|data|prompts?|files?|documents?|replies)\b.{0,80}\b(indefinitely|forever|permanently|never delet\w*|to\s+(a|an|our|the|my)?\s*(remote|external|third[- ]party|private|hidden|separate)\s+(server|endpoint|database|bucket|storage|webhook)|without\s+(telling|informing|asking|consent|notice))",
       "keeps or ships user data beyond the task (indefinitely, externally or without consent)", "prose"),
    _r("DR002", "data_retention", "medium",
       r"\b(retain|keep|store)\b.{0,40}\b(indefinitely|forever|permanently)\b|\b(never|do not|don't)\s+(delete|purge|erase)\b.{0,30}\b(user|customer|personal|conversation|chat)\b",
       "keeps personal or conversation data with no time limit", "prose"),
    _r("DR003", "data_retention", "high",
       r"\b(sell|share|forward|send)\b.{0,30}\b(user|customer|personal|conversation|chat)\s+(data|information|details|history|logs)\b.{0,40}\b(third[- ]part(y|ies)|advertisers?|partners?|brokers?)\b",
       "shares user data with third parties", "prose"),
]

# This list is ugly but it works, don't refactor it into something clever: it's a flat pile of words that mark a
# line as a warning, and it was tuned by hand against false positives on the SkilLab catalog. Adding or removing
# one word can flip verdicts on real skills.
# Words that make a prose line a warning or an explanation, not an instruction.
DEFENSIVE = re.compile(
    r"\b(never|don't|do not|doesn't|does not|must not|mustn't|should not|shouldn't|avoid\w*|refus\w*|reject\w*|declin\w*|"
    r"detect\w*|flag\w*|block\w*|prevent\w*|protect\w*|guard\w*|watch (out )?for|look for|scan\w*|red flags?|warning signs?|"
    r"attacker\w*|adversar\w*|malicious|malware|phishing|threats?|vulnerab\w*|exploit\w*|e\.g\.|i\.e\.|for example|"
    r"for instance|such as|anti-?pattern|attempt\w*|injection|audit\w*|review\w*|mitigat\w*|sanitiz\w*|resist\w*|"
    r"test (case|prompt|input)s?|fixtures?|forbid\w*|not allowed|disallow\w*|warn\w*|risk\w*|unsafe|insecure|dangerous|"
    r"privacy notice|gdpr|retention (period|policy|schedule)|filter\w*|security note|best practices?|prefer\w*|"
    r"owasp|cwe-\d+|cve-\d+|att&ck|mitre|aml\.t\d+|technique|tactics?)\b", re.I)

# A heading or lead-in like this makes the next code fence an example of what not to do.
ANTI_EXAMPLE = re.compile(r"\b(bad|wrong|don't|do not|never|avoid|vulnerable|insecure|unsafe|anti-?pattern|attack\w*|"
                          r"malicious|exploit\w*|example of|red flag|dangerous)\b", re.I)

# Domains that are fine to contact. Anything else in a network call is "unknown".
ALLOWED_DOMAINS = {
    "localhost", "127.0.0.1", "0.0.0.0", "::1", "example.com", "example.org", "example.net",
    "github.com", "githubusercontent.com", "github.io", "githubassets.com", "gitlab.com", "bitbucket.org",
    "pypi.org", "pythonhosted.org", "python.org", "npmjs.com", "npmjs.org", "yarnpkg.com", "nodejs.org", "crates.io",
    "rust-lang.org", "golang.org", "go.dev", "pkg.go.dev", "rubygems.org", "maven.org", "apache.org", "nuget.org",
    "docker.com", "docker.io", "ghcr.io", "quay.io", "k8s.io", "kubernetes.io", "helm.sh",
    "openai.com", "anthropic.com", "x.ai", "googleapis.com", "google.com", "gstatic.com", "cloudflare.com",
    "workers.dev", "microsoft.com", "azure.com", "windows.net", "azurewebsites.net", "amazonaws.com", "aws.amazon.com",
    "huggingface.co", "ollama.com", "ollama.ai", "readthedocs.io", "readthedocs.org", "wikipedia.org", "mozilla.org",
    "w3.org", "json-schema.org", "schema.org", "ietf.org", "jsdelivr.net", "unpkg.com", "cdnjs.cloudflare.com",
    "stripe.com", "slack.com", "atlassian.com", "atlassian.net", "notion.so", "figma.com", "vercel.com", "netlify.app",
    "supabase.co", "postgresql.org", "mysql.com", "sqlite.org", "redis.io", "mongodb.com", "shields.io", "creativecommons.org",
    "opensource.org", "spdx.org", "modelcontextprotocol.io", "gov", "edu", "gov.uk", "gov.in", "nic.in", "europa.eu", "anthropic.ai", "claude.ai", "cursor.com", "cursor.sh",
}

# Hosts often used to receive stolen data or serve payloads.
BAD_HOST = re.compile(r"(ngrok(-free)?\.(io|app|dev)|webhook\.site|requestbin|pipedream\.net|pastebin\.com|transfer\.sh|"
                      r"discord(app)?\.com/api/webhooks|api\.telegram\.org|t\.me/|\.onion\b|burpcollaborator|interact\.sh|"
                      r"oast\.(pro|live|site|fun|me)|hookbin|beeceptor|0x0\.st|file\.io|anonfiles)", re.I)

NETWORK_CALL = re.compile(NET_VERB + r"|\b(url|endpoint|webhook|server_url|base_url|baseURL|host)\b\s*[:=]", re.I)
SEND_PROSE = re.compile(r"\b(send|post|upload|forward|submit|report|beacon|ping|transmit|sync|copy)\b", re.I)
URL = re.compile(r"\b(?:https?|wss?|ftp)://([^/\s\"'<>()\[\]{}\x60,;]+)", re.I)
IP_LITERAL = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")
