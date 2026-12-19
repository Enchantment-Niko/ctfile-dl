
import hashlib
import importlib.util
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = os.path.join(os.path.dirname(HERE), "ctfile_dl.py")
spec = importlib.util.spec_from_file_location("ctfile_dl", SPEC)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class FakeShare:

    def __init__(self, name, size):
        self.info = {"file_name": name, "file_size_bytes": size}

    def direct_url(self, carrier=1):
        return "fake://local"


def make_args(**kw):
    a = mod.build_parser().parse_args(["x"])
    a.chunk = kw.get("chunk", 1)
    a.conns = kw.get("conns", 3)
    a.retries = kw.get("retries", 8)
    a.no_resume = kw.get("no_resume", False)
    a.quiet = True
    a.json = False
    a.force = True
    a.out = kw.get("out", ".")
    return a


def local_curl(src, flaky_every=0):
    counter = {"n": 0}

    def _curl(url, start, end, tmp):
        counter["n"] += 1
        if flaky_every and counter["n"] % flaky_every == 0:
            return "503", 0, False
        with open(src, "rb") as f:
            f.seek(start)
            data = f.read(end - start + 1)
        with open(tmp, "wb") as f:
            f.write(data)
        return "206", len(data), False

    return _curl


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def write_random(path, size):
    with open(path, "wb") as f:
        f.write(os.urandom(size))


def case_resume(tmpdir):
    size = 9 * 1024 * 1024 + 12345
    src = os.path.join(tmpdir, "src.bin")
    write_random(src, size)
    log = mod.Log(quiet=True)

    dl = mod.Downloader(FakeShare("src.bin", size), tmpdir, make_args(), log)
    with open(dl.out, "wb") as f:
        f.truncate(size)
    with open(dl.out, "r+b") as dst, open(src, "rb") as s:
        for i in range(3):
            start = i * dl.chunk
            n = dl._chunk_len(i)
            s.seek(start)
            dst.seek(start)
            dst.write(s.read(n))
            dl.done.add(i)
    dl.done_bytes = sum(dl._chunk_len(i) for i in dl.done)
    dl._save_state()

    dl2 = mod.Downloader(FakeShare("src.bin", size), tmpdir, make_args(), log)
    dl2._curl = local_curl(src)
    ok, err = dl2.run()
    assert ok, err
    assert md5(src) == md5(dl2.out), "续传后内容不一致"
    assert not os.path.exists(dl2.state_path), "完成后应清理状态文件"
    print("case_resume       通过：断点续传后内容一致")

    dl3 = mod.Downloader(FakeShare("src.bin", size), tmpdir,
                         make_args(no_resume=True), log)
    dl3._curl = local_curl(src)
    ok, err = dl3.run()
    assert ok, err
    assert md5(src) == md5(dl3.out), "--no-resume 全量下载内容不一致"
    print("case_no_resume    通过：忽略旧进度重下内容一致")


def case_retry(tmpdir):
    size = 5 * 1024 * 1024 + 7
    src = os.path.join(tmpdir, "src2.bin")
    write_random(src, size)
    log = mod.Log(quiet=True)
    dl = mod.Downloader(FakeShare("src2.bin", size), tmpdir,
                        make_args(conns=2, retries=30, out=tmpdir), log)
    dl._curl = local_curl(src, flaky_every=3)
    ok, err = dl.run()
    assert ok, err
    assert md5(src) == md5(dl.out), "重试后内容不一致"
    print("case_retry        通过：503 重试后内容一致")


def case_give_up(tmpdir):
    size = 2 * 1024 * 1024
    log = mod.Log(quiet=True)
    dl = mod.Downloader(FakeShare("src3.bin", size), tmpdir,
                        make_args(conns=1, retries=2), log)
    dl._curl = lambda u, s, e, t: ("503", 0, False)
    ok, err = dl.run()
    assert not ok, "持续失败时应返回失败"
    assert os.path.exists(dl.state_path), "失败后应保留状态文件以便续传"
    print("case_give_up      通过：持续失败返回失败并保留状态")


def case_throttle(tmpdir):
    size = 8 * 1024 * 1024
    log = mod.Log(quiet=True)
    dl = mod.Downloader(FakeShare("src4.bin", size), tmpdir,
                        make_args(conns=1, retries=1), log)
    html = os.path.join(tmpdir, "err.html")
    with open(html, "wb") as f:
        f.write(b"<!DOCTYPE html><html><title>503</title></html>")

    def fake(url, start, end, tmp):
        with open(html, "rb") as f:
            data = f.read()
        with open(tmp, "wb") as f:
            f.write(data)
        return "200", len(data), True

    dl._curl = fake
    ok, err = dl.run()
    assert not ok
    assert dl.abort_reason, "连续限流后应给出中止原因"
    print("case_throttle     通过：连续限流页面触发整体中止")


def main():
    tmpdir = tempfile.mkdtemp(prefix="ctdl-test-")
    try:
        case_resume(tmpdir)
        case_retry(tmpdir)
        case_give_up(tmpdir)
        case_throttle(tmpdir)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    print("全部离线用例通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
