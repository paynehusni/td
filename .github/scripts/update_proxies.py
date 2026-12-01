
import base64
import ipaddress
import sys
import time
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

HTTP_URL = (
    "https://g.blfrp.cn/"
    "https://raw.githubusercontent.com/fmw86/free-proxy-pool/main/http_residential.txt"
)

SOCKS_URL = (
    "https://cdn.gh-proxy.org/"
    "https://raw.githubusercontent.com/fmw86/free-proxy-pool/main/socks5_residential.txt"
)

OUTPUT_FILE = "td.txt"
MAX_RETRIES = 3
TIMEOUT = 30


def fetch_data(url):
    """获取数据，失败时自动重试。"""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            request = Request(
                url,
                headers={"User-Agent": "Mozilla/5.0 GitHub-Actions-Proxy-Updater"}
            )

            with urlopen(request, timeout=TIMEOUT) as response:
                if response.status != 200:
                    raise RuntimeError(f"HTTP status: {response.status}")

                data = response.read()

                if not data:
                    raise RuntimeError("服务器返回空数据")

                return data.decode("utf-8-sig")

        except Exception as e:
            print(
                f"[WARN] 获取失败 ({attempt}/{MAX_RETRIES}): {e}",
                file=sys.stderr
            )

            if attempt < MAX_RETRIES:
                time.sleep(attempt * 5)

    raise RuntimeError(f"无法获取数据: {url}")


def parse_proxy(line):
    """验证 IP:PORT，并返回规范化的 IP + 端口去重键。"""
    line = line.strip()

    if not line or line.startswith("#"):
        return None

    # 兼容源文件中意外包含的协议前缀
    for prefix in ("http://", "socks://", "socks5://"):
        if line.lower().startswith(prefix):
            line = line[len(prefix):]
            break

    try:
        # 支持 IPv4:PORT 和 [IPv6]:PORT
        if line.startswith("["):
            end = line.find("]")
            if end == -1 or line[end + 1:end + 2] != ":":
                return None
            host = line[1:end]
            port_text = line[end + 2:]
        else:
            host, separator, port_text = line.rpartition(":")
            if not separator or ":" in host:
                return None

        ip = ipaddress.ip_address(host)
        port = int(port_text)

        if not 1 <= port <= 65535:
            return None

        key = (ip.version, ip.packed, port)

        return key, line

    except (ValueError, TypeError):
        return None


def process_source(content, protocol, seen):
    """添加协议前缀，并按 IP + 端口去重。"""
    result = []
    invalid = 0
    duplicates = 0

    for line in content.splitlines():
        parsed = parse_proxy(line)

        if parsed is None:
            if line.strip() and not line.strip().startswith("#"):
                invalid += 1
            continue

        key, address = parsed

        if key in seen:
            duplicates += 1
            continue

        seen.add(key)
        result.append(f"{protocol}://{address}")

    print(
        f"[INFO] {protocol}: 新增 {len(result)}, "
        f"重复 {duplicates}, 无效 {invalid}"
    )

    return result


def main():
    print("[INFO] 开始获取 HTTP 代理...")
    http_content = fetch_data(HTTP_URL)

    print("[INFO] 开始获取 SOCKS5 代理...")
    socks_content = fetch_data(SOCKS_URL)

    # 两个源都成功获取后才开始处理
    seen = set()

    # HTTP 优先，协议不同但 IP + 端口相同也视为重复
    proxies = process_source(http_content, "http", seen)
    proxies += process_source(socks_content, "socks", seen)

    if not proxies:
        raise RuntimeError("没有获取到任何有效代理，取消更新以保护原文件")

    # UTF-8 编码后进行标准 Base64 编码
    plain_text = "\n".join(proxies) + "\n"
    encoded = base64.b64encode(
        plain_text.encode("utf-8")
    ).decode("ascii")

    # 覆写文件；文件不存在时自动创建
    with open(OUTPUT_FILE, "w", encoding="ascii", newline="\n") as f:
        f.write(encoded + "\n")

    print("=" * 45)
    print(f"[SUCCESS] 代理总数: {len(proxies)}")
    print(f"[SUCCESS] 输出文件: {OUTPUT_FILE}")
    print(f"[SUCCESS] Base64 长度: {len(encoded)}")
    print("=" * 45)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        sys.exit(1)