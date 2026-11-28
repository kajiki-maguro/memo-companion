// ファイルを端末の外へ渡す。iPhone は <a download> が使いにくいので、共有シート（navigator.share）を先に試す
// （docs/pwa.md「実機で確かめること」#6）。使えないブラウザ（パソコンなど）はダウンロードにする。

function download(name, text) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/markdown;charset=utf-8" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/**
 * @returns {Promise<"shared"|"downloaded"|"cancelled">}
 */
export async function shareOrDownload(name, text) {
  const file = new File([text], name, { type: "text/markdown" });
  if (navigator.canShare?.({ files: [file] })) {
    try {
      await navigator.share({ files: [file], title: name });
      return "shared";
    } catch (err) {
      if (err?.name === "AbortError") return "cancelled"; // 共有シートを閉じた
      // NotAllowedError など（ユーザー操作から時間がたった等）はダウンロードに切り替える
    }
  }
  download(name, text);
  return "downloaded";
}
