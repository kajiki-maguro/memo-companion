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

export const ITEMS = [
  // ---- 手元の PC（sakura.py の出力を見る） ----
  { id: "S1", devices: ["pc"], title: "展開後の .cgi が 755 のまま",
    steps: ["`python tools/sakura.py deploy` の最後、または `status` の [S1] を見る", "memos.cgi・me.cgi・ask.cgi が -rwxr-xr-x ならよい"] },
  { id: "S2", devices: ["pc"], title: "トークンを作れて、tokens.txt が 600",
    steps: ["`python tools/sakura.py token \"わたしのAndroid\"` で QR が出る", "`status` の [S9] に tokens.txt が出てこなければよい（600 でないものだけが出る）"] },
  { id: "S6", devices: ["pc"], title: "同じメモが二重にならない",
    steps: ["スマホでアプリを開き直して、送り直しが起きるようにする（電波を切って記録 → 戻す、など）", "`python tools/sakura.py cat memos/<年-月>.md` で、同じ ID の見出しが1つだけかを見る"] },
  { id: "S8", devices: ["pc"], title: "公開フォルダに __pycache__ ができていない",
    steps: ["まとめ処理や相談を動かしたあとに `status` の [S8] を見る", "何も出なければよい"] },
  { id: "S9", devices: ["pc"], title: "データの置き場が 700、ファイルが 600",
    steps: ["`status` の [S9] を見る", "drwx------ で、「600 でない」の行が出なければよい"] },
  { id: "S10", devices: ["pc"], title: "ダイジェストができる（偽の AI → 本物の AI）",
    steps: ["`python tools/sakura.py run digest --max 21`", "21日分の「メモ N件 → N行」が出て、「その日に無い ID」が出ないかを見る", "`status` の [AI] でリクエストの数を見る"] },
  { id: "S11", devices: ["pc"], title: "テーマと自分像の提案ができ、カードに分かれる",
    steps: ["`python tools/sakura.py run reflect all --days 60`", "「自分像の提案: N件」が出て、「メモに無い ID」が出ないかを見る"] },
  { id: "S15", devices: ["pc"], title: "相談で AI に渡す中身と、返事にかかる秒数",
    steps: ["スマホで相談したあと `python tools/sakura.py ls` で asks/ の ID を見る", "`python tools/sakura.py run ask show <ID>` で字数を見る", "`python tools/sakura.py cat asks/<ID>.json` で seconds と unknown を見る"] },

  // ---- スマホ ----
  { id: "S3", devices: ["android"], title: "QR を読むと、ログインした状態で開き、URL からトークンが消える", auto: "token",
    steps: ["手元で `python tools/sakura.py token \"端末の名前\"` を動かし、出た QR をスマホのカメラで読む", "開いた画面のアドレス欄に token= が残っていないかを見る"] },
  { id: "S4", devices: ["android"], title: "1件記録すると、時刻の横の ● が消える", auto: "unsent",
    steps: ["何か1件書いて「記録」を押す", "数秒で ● が消えるかを見る（手元で `python tools/sakura.py cat memos/<年-月>.md` を見ると、本文が入っている）"] },
  { id: "S5", devices: ["android"], title: "電波を切って記録 → 電波を戻すと送られる", auto: "unsent",
    steps: ["機内モードにして1件記録する（● が付く）", "機内モードを切り、画面に戻る", "● が消えるかを見る"] },
  { id: "S12", devices: ["android"], title: "「提案が N 件」が出て、承認・言い直し・却下ができる", auto: "server",
    steps: ["手元で `python tools/sakura.py run reflect all --days 60` を動かしてから開き直す", "入力欄の上の「見る」を押し、1枚ずつ承認・言い直し・却下を試す"] },
  { id: "S14", devices: ["android"], title: "根拠のメモのボタンを押すと、メモの本文が出る",
    steps: ["提案のカード、または相談の返事を開く", "「根拠のメモ」の日付のボタンを押す"] },
  { id: "S13", devices: ["android", "iphone"], title: "書き出し（USER.md・メモ）で共有シートが開き、ファイルとして保存できる", auto: "share",
    steps: ["メニュー →「USER.md を書き出す」", "共有シートで保存先（iPhone は「ファイルに保存」、Android はファイルやドライブ）を選び、開けるかを見る", "「メモを書き出す」も同じように試す"] },
  { id: "S16", devices: ["android", "iphone"], title: "相談すると、返事が差し込まれる（借りた iPhone では偽の AI で1回だけ）", auto: "asks",
    steps: ["「💬相談」で1件相談する", "待っている間にもう1件記録できるかを見る", "返事が届くまでの秒数を下の自動の欄で見る"] },
  { id: "S17", devices: ["android"], title: "返事が、メモに書いたことに沿っている（作り話がない。本物の AI のとき）",
    steps: ["返事を開き、根拠のメモのボタンを1つずつ押す", "返事の言っていることが、そのメモに書いてあるかを見る"] },
  { id: "S18", devices: ["android"], title: "電波を切って相談 → 電波を戻すと、返事が届く。閉じて開き直しても取りに来る", auto: "asks",
    steps: ["機内モードで「💬相談」する", "機内モードを切る → 返事が届くかを見る", "もう1件相談したら、返事が来る前にアプリを閉じ、少しして開き直す"] },
  { id: "P2", devices: ["android", "iphone"], title: "ホーム画面に追加 → アイコンと名前「メモ」、全画面で開く", auto: "standalone",
    steps: ["iPhone は Safari の共有ボタン →「ホーム画面に追加」。Android は Chrome のメニュー →「ホーム画面に追加」（「アプリをインストール」）", "ホーム画面のアイコンから開き、アドレス欄が無いかを見る", "ここで「✓確認」を開き直すと、自動の欄が「はい」になる"] },
  { id: "P9", devices: ["iphone"], title: "ホーム画面のアプリでもログインできている", auto: "token",
    steps: ["ホーム画面のアプリで「✓確認」を開き、自動の欄の「ログイン」を見る", "いいえなら、ホーム画面のアプリの中で QR の URL を開く方法を探す（iPhone は Safari と保存場所が分かれる）"] },
  { id: "P3", devices: ["android"], title: "機内モードで開いて記録 → 閉じて開き直しても残る", auto: "sw",
    steps: ["一度開いたあと、機内モードにする", "アプリを閉じて開き直し、1件記録する", "もう一度閉じて開き直し、残っているかを見る"] },
  { id: "P4", devices: ["android", "iphone"], title: "入力欄をタップしても、キーボードで入力欄やボタンが隠れない",
    steps: ["入力欄をタップしてキーボードを出す", "入力欄・「記録」「相談」のボタンが見えているかを見る"] },
  { id: "P5", devices: ["android", "iphone"], title: "ノッチやホームバーに文字やボタンが重ならない", auto: "safeArea",
    steps: ["画面の上と下の端を見る", "横向きにしても見る"] },
  { id: "P7", devices: ["android", "iphone"], title: "メニュー → 取り込み → .md のファイルを選べる",
    steps: ["メニュー →「メモを取り込む」", ".md が灰色にならずに選べるかを見る"] },
  { id: "P8", devices: ["android"], title: "数日使わずに置いても、メモが残っている", auto: "persisted",
    steps: ["3日以上あけて開く", "メモが残っているかを見る（自動の欄に、初めて開いてからの日数が出る）"] },
  { id: "P9d", devices: ["android", "iphone"], title: "ダークモードで読める", auto: "dark",
    steps: ["設定でダークモードにする", "文字・返事・カードが読めるかを見る"] },
  { id: "P10", devices: ["iphone"], title: "記事用のスクリーンショットを撮った",
    steps: ["ホーム画面に追加の手順・タイムライン・提案のカード・相談の返事を撮る", "ダミー人物の画面だけを撮る（自分のメモを写さない）"] },
];

/** 端末の種類からの既定（iPhone・iPad → iphone、Android → android、それ以外 → all）。 */
export function defaultDevice(ua) {
  if (/iPhone|iPad|iPod/.test(ua)) return "iphone";
  if (/Android/.test(ua)) return "android";
  return "all";
}

export const itemsFor = (device) => (device === "all" ? ITEMS : ITEMS.filter((it) => it.devices.includes(device)));
