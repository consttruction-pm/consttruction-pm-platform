import io

NAME = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
raw = io.open(NAME, "rb").read()
crlf = raw.count(b"\r\n")
lone = raw.count(b"\n") - crlf
print("before crlf=%d lone_lf=%d" % (crlf, lone))
text = raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
io.open(NAME, "wb").write(text)
after = io.open(NAME, "rb").read()
print("after crlf=%d lone_lf=%d identical_to_input_of_normalise=%s" % (
    after.count(b"\r\n"), after.count(b"\n") - after.count(b"\r\n"), after == text))
print("bytes=%d sha256_len=%d" % (len(after), len(after)))
