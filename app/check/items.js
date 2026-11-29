// 人が確かめる項目（docs/server.md の S と、docs/pwa.md「実機で確かめること」の P）。
// devices: どの端末で見るか（docs/staging.md「端末の分け方」）。
//   pc      … 手元の PC で tools/sakura.py の出力を見る（確認スクリプト A ができたら自動にする）
//   android … AI とつないで実際に動かす（自分の端末）
//   iphone  … 借りて、iPhone でしか分からない画面だけを見る（40分以内）
// auto は、check.js の hint() が自動で測って横に出すもの。項目を変えたら docs の表もそろえる。
export const DEVICES = [
  { id: "android", label: "Android" },
  { id: "iphone", label: "借りた iPhone" },
  { id: "pc", label: "手元の PC" },
  { id: "all", label: "全部" },
];

// 基本は Chrome。それ以外は、実機で差が出たものだけを抜粋する。
// Comet は UA が Chrome と同じになるので、自動では分けられない（2026-11-29 の確認）。
export const BROWSERS = [
  { id: "chrome", label: "Chrome（基本）" },
  { id: "comet", label: "Comet" },
  { id: "samsung", label: "Samsung Internet" },
  { id: "firefox", label: "Firefox" },
  { id: "safari", label: "Safari" },
];

export const ITEMS = [
  // ---- 手元の PC（sakura.py の出力を見る） ----
  { id: "S1", devices: ["pc"], title: "展開後の .cgi が 755 のまま",
    steps: [
      "PowerShell で D:\\md_index\\memo-companion を開く",
      "python tools/sakura.py status を実行する",
      "[S1] の ask.cgi・me.cgi・memos.cgi が、3行とも -rwxr-xr-x で始まれば ○。1行でも違えば ×",
    ] },
  { id: "S2", devices: ["pc"], title: "トークンを作れて、tokens.txt が 600",
    steps: [
      "同じフォルダで python tools/sakura.py token \"わたしのAndroid\" を実行する",
      "見るもの: 手元に QR のページが開くか。続けて status の [S9]",
      "○: QR が開き、[S9] の「600 でない」に tokens.txt が無い。×: QR が出ない、または tokens.txt が「600 でない」に出る",
    ] },
  { id: "S6", devices: ["pc"], title: "同じメモが二重にならない",
    steps: [
      "スマホで同じメモを二度送る（電波を切って記録し、戻してからアプリを開き直す）",
      "見るもの: python tools/sakura.py cat memos/2026-11.md の見出し（## のあとの ID）",
      "○: 同じ ID の見出しが1回だけ。×: 同じ ID が2回以上ある",
    ] },
  { id: "S8", devices: ["pc"], title: "公開フォルダに __pycache__ ができていない",
    steps: [
      "見るもの: status の [S8] と、次の見出し [S9] のあいだ",
      "○: そのあいだにパスが1行も無い。×: __pycache__ のパスが1行でもある",
    ] },
  { id: "S9", devices: ["pc"], title: "データの置き場が 700、ファイルが 600",
    steps: [
      "見るもの: status の [S9]。1行目の先頭と、「600 でない」の行",
      "○: 1行目が drwx------ で始まり、「600 でない」が無い、または memos/.lock だけ。×: 1行目が違う、または .md や tokens.txt や secrets.env が「600 でない」に出る",
    ] },
  { id: "S10", devices: ["pc"], title: "ダイジェストができる（偽の AI → 本物の AI）",
    steps: [
      "同じフォルダで python tools/sakura.py run digest --max 21 を実行する",
      "見るもの: 「日付: メモ N件 → N行」の各行",
      "○: 「その日に無い ID」が1行も無い。作る日が0でも、以前の分が残っていれば ○。×: 「その日に無い ID」が1行でもある、またはコマンドが失敗する",
    ] },
  { id: "S11", devices: ["pc"], title: "テーマと自分像の提案ができ、カードに分かれる",
    steps: [
      "同じフォルダで、次をそのまま貼る（ハイフンは2つ）: python tools/sakura.py run reflect all --days 60",
      "見るもの: 最後の「自分像の提案: N件」の行",
      "○: N が 1 以上で、「メモに無い ID」が無い。×: N が 0、または「メモに無い ID」がある",
    ] },
  { id: "S15", devices: ["pc"], title: "相談で AI に渡す中身と、返事にかかる秒数",
    steps: [
      "スマホで相談したあと、python tools/sakura.py ls で asks/ のファイル名（問いの ID）を見る",
      "見るもの: python tools/sakura.py run ask show <ID> の最終行「N字 / 拾ったメモ …」。続けて python tools/sakura.py cat asks/<ID>.json の status・unknown・seconds",
      "○: 字数が出て、拾ったメモが「なし」ではなく、status が done、unknown が空、seconds が数字。×: 拾ったメモがなし、unknown に ID がある、status が error",
    ] },

  // ---- スマホ ----
  { id: "S3", devices: ["android"], title: "QR を読むと、ログインした状態で開き、URL からトークンが消える", auto: "token",
    steps: [
      "PC で python tools/sakura.py token \"わたしのAndroid\" を実行し、出た QR をカメラで読む",
      "見るもの: この項目の自動の欄（ログイン、URL にトークンが残っている）",
      "○: ログインが「はい」で、トークンが残っているが「いいえ」。×: ログインが「いいえ」。アドレス欄から token= が消えていても、ログインがいいえなら ×",
    ] },
  { id: "S4", devices: ["android"], title: "1件記録すると、時刻の横の ● が消える", auto: "unsent",
    steps: [
      "1件書いて「記録」を押し、数秒待つ",
      "見るもの: そのメモの時刻の横の ● と、自動の欄の「未送信」",
      "○: ● が消え、未送信が減る。×: ● が残る、または未送信が減らない",
    ] },
  { id: "S5", devices: ["android"], title: "電波を切って記録 → 電波を戻すと送られる", auto: "unsent",
    steps: [
      "機内モードで1件記録する。● が付いたままなら、機内モードを切って画面に戻る",
      "見るもの: ● と、自動の欄の「未送信」",
      "○: 電波を戻したあとに ● が消え、未送信が減る。×: 電波を戻しても ● が残る",
    ] },
  { id: "S12", devices: ["android"], title: "「提案が N 件」が出て、承認・言い直し・却下ができる", auto: "server",
    steps: [
      "入力欄の上の「提案が N 件」を見て「見る」を開く。承認、言い直し、却下を1枚ずつ押す",
      "見るもの: 件数の表示と、押したカードが待ちから消えるか。自動の欄は「つながる」か",
      "○: N が 1 以上で、3つの操作のどれもがカードを待ちから外す。×: 件数が無い、自動が「つないでいない」、または押してもカードが残る",
    ] },
  { id: "S14", devices: ["android"], title: "根拠のメモのボタンを押すと、メモの本文が出る",
    steps: [
      "提案のカード、または相談の返事で「根拠のメモ」の日付を押す",
      "見るもの: ボタンの下に出る文",
      "○: メモの本文が出る。×: 何も出ない、または ID だけが出る",
    ] },
  { id: "S13", devices: ["android", "iphone"], title: "書き出し（USER.md・メモ）で共有シートが開き、ファイルとして保存できる", auto: "share",
    steps: [
      "メニューの「USER.md を書き出す」と「メモを書き出す」を、それぞれ保存して開く",
      "見るもの: 共有シートかダウンロードで得たファイルの中身。自動の「共有シートでファイルを渡せる」は参考（パソコンはダウンロードでもよい）",
      "○: 両方とも開けて、見出しか本文がある。×: 保存できない、プレビューだけで閉じる、または中身が空",
    ] },
  { id: "S16", devices: ["android", "iphone"], title: "相談すると、返事が差し込まれる（借りた iPhone では偽の AI で1回だけ）", auto: "asks",
    steps: [
      "「💬相談」で1件送る。待っているあいだに、別のメモを「記録」できるかも見る",
      "見るもの: タイムラインに差し込まれる返事と、自動の欄の「返事あり」「失敗」",
      "○: 待ちのあいだも記録でき、返事が入り、返事ありが 1 以上で失敗が 0。×: 失敗が 1 以上、または 1 分待っても返事ありが 0",
    ] },
  { id: "S17", devices: ["android"], title: "返事が、メモに書いたことに沿っている（作り話がない。本物の AI のとき）",
    steps: [
      "返事の文を1文ずつ読み、根拠のメモを開いて突き合わせる",
      "見るもの: 返事の文と、開いたメモの本文",
      "○: 返事の各文が、開いたメモのどれかに書いてある。×: どのメモにも無いことが返事にある",
    ] },
  { id: "S18", devices: ["android"], title: "電波を切って相談 → 電波を戻すと、返事が届く。閉じて開き直しても取りに来る", auto: "asks",
    steps: [
      "機内モードで「💬相談」し、電波を戻す。もう1件は、返事の前にアプリを閉じて開き直す",
      "見るもの: 相談のメモが残っているかと、あとに差し込まれる返事。自動の「返事あり」",
      "○: どちらの相談もメモが残り、返事が届く。×: 相談のメモが消える、または返事が来ない",
    ] },
  { id: "P2", devices: ["android", "iphone"], title: "ホーム画面に追加 → アイコンと名前「メモ」、全画面で開く", auto: "standalone",
    steps: [
      "Chrome はメニュー →「ホーム画面に追加」。iPhone は Safari の共有 →「ホーム画面に追加」。ほかのブラウザは上の「ブラウザ」で別枠",
      "見るもの: ホーム画面の名前とアイコン、開いたときのアドレス欄、自動の「ホーム画面から開いている」",
      "○: 名前が「メモ」で、アドレス欄が無く、自動が「はい」。×: 名前かアイコンが違う、アドレス欄がある、または自動が「いいえ」",
    ] },
  { id: "P9", devices: ["iphone"], title: "ホーム画面のアプリでもログインできている", auto: "token",
    steps: [
      "ホーム画面のアイコンから開き、「✓確認」のこの項目を見る",
      "見るもの: 自動の欄の「ログイン」",
      "○: ログインが「はい」。×: 「いいえ」（Safari でログインできていても、ホーム画面のアプリがいいえなら ×）",
    ] },
  { id: "P3", devices: ["android"], title: "機内モードで開いて記録 → 閉じて開き直しても残る", auto: "sw",
    steps: [
      "一度開いたあと機内モードにし、アプリを閉じて開き直し、1件記録する。もう一度閉じて開き直す",
      "見るもの: いま書いたメモがタイムラインに残っているか。自動の Service Worker は参考",
      "○: メモが残っている。×: 消えている",
    ] },
  { id: "P4", devices: ["android", "iphone"], title: "入力欄をタップしても、キーボードで入力欄やボタンが隠れない",
    steps: [
      "入力欄をタップしてキーボードを出す。折りたたみは開いたメイン画面で見る。カバー画面はメモに書き、判定には入れない",
      "見るもの: 入力欄、「記録」、「💬相談」",
      "○: 3つとも見えている。×: 1つでもキーボードの下に隠れる",
    ] },
  { id: "P5", devices: ["android", "iphone"], title: "ノッチやホームバーに文字やボタンが重ならない", auto: "safeArea",
    steps: [
      "縦と横の両方で、画面の上端と下端を見る",
      "見るもの: 文字やボタンがノッチやホームバーに乗っていないか。自動の余白の数字は参考",
      "○: 縦でも横でも重ならない。×: 1か所でも重なる。余白が 0 でも、重なって見えなければ ○",
    ] },
  { id: "P7", devices: ["android", "iphone"], title: "メニュー → 取り込み → .md のファイルを選べる",
    steps: [
      "メニュー →「メモを取り込む」で .md を1つ選ぶ",
      "見るもの: ファイル選択で .md が選べるか、選んだあとのタイムライン",
      "○: .md を選べて、その本文がタイムラインに出る。×: .md が灰色で選べない、または選んでも何も増えない",
    ] },
  { id: "P8", devices: ["android"], title: "数日使わずに置いても、メモが残っている", auto: "persisted",
    steps: [
      "3日以上あけてから開く。自動の「初めて開いてから N 日」を見る",
      "見るもの: 前に書いたメモが残っているか",
      "N が 3 未満なら − とばす。○: N が 3 以上で、前のメモが残っている。×: N が 3 以上なのにメモが消えている",
    ] },
  { id: "P9d", devices: ["android", "iphone"], title: "ダークモードで読める", auto: "dark",
    steps: [
      "端末の設定でダークモードにしてから、この画面を開く",
      "見るもの: メモの文字、返事、提案のカード。自動が「ダークモード: はい」になっているか",
      "○: 自動が「はい」で、文字が背景と分かれて読める。×: 自動が「いいえ」のまま、または文字が背景に溶けて読めない",
    ] },
  { id: "P10", devices: ["iphone"], title: "記事用のスクリーンショットを撮った",
    steps: [
      "撮るもの: ホーム画面に追加の手順、タイムライン、提案のカード、相談の返事の4枚",
      "見るもの: 4枚ともダミー人物の画面だけか",
      "○: 4枚あり、自分の実際のメモが写っていない。×: 1枚でも無い、または自分のメモが写っている",
    ] },
];

/** 端末の種類からの既定（iPhone・iPad → iphone、Android → android、それ以外 → all）。 */
export function defaultDevice(ua) {
  if (/iPhone|iPad|iPod/.test(ua)) return "iphone";
  if (/Android/.test(ua)) return "android";
  return "all";
}

/** ブラウザの既定。Comet は名前が UA に無いことがあるので、そのときは Chrome になる。画面で選び直す。 */
export function defaultBrowser(ua) {
  if (/Comet/i.test(ua)) return "comet";
  if (/SamsungBrowser/i.test(ua)) return "samsung";
  if (/Firefox|FxiOS/i.test(ua)) return "firefox";
  if (/iPhone|iPad|iPod/.test(ua)) return "safari";
  return "chrome";
}

export const itemsFor = (device) => (device === "all" ? ITEMS : ITEMS.filter((it) => it.devices.includes(device)));
