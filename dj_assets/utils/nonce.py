import re

# Stands for the nonce in cache keys, cached output and the offline manifest. A
# nonce is different in every response, so its value can't be part of them.
NONCE_PLACEHOLDER = "__assets_nonce_placeholder__"

# The content of a script or style is matched too, so that a tag inside a string
# in the content isn't taken for a tag.
TAG_PATTERN = re.compile(
    r"<!--.*?-->"
    r"|(?P<start><(?P<name>script|style)\b[^>]*>)(?P<rest>.*?</(?P=name)\s*>)"
    r"|(?P<link><link\b[^>]*>)",
    re.DOTALL | re.IGNORECASE,
)
NONCE_PATTERN = re.compile(
    r"""(?P<before>\snonce\s*=\s*)(?P<quote>["'])(?P<nonce>[\w+/=-]*)(?P=quote)""",
    re.ASCII | re.IGNORECASE,
)


def hide_nonce(content):
    """
    Replace the nonce of the tags in ``content`` with a placeholder. Return the
    new content and the nonce, which is None if there isn't exactly one.
    """
    if "nonce" not in content.lower():
        return content, None

    nonces = set()

    def replace_nonce(match):
        nonces.add(match["nonce"])
        return f'{match["before"]}"{NONCE_PLACEHOLDER}"'

    def replace_tag(match):
        tag = match["start"] or match["link"]
        if tag is None:
            return match[0]
        return NONCE_PATTERN.sub(replace_nonce, tag, count=1) + (match["rest"] or "")

    hidden = TAG_PATTERN.sub(replace_tag, content)
    if len(nonces) != 1:
        return content, None
    return hidden, nonces.pop()


def show_nonce(content, nonce):
    """
    Put the nonce back that ``hide_nonce`` returned.
    """
    if nonce is None:
        return content
    return content.replace(NONCE_PLACEHOLDER, nonce)
