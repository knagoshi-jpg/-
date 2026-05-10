import os
from datetime import datetime, timezone, timedelta

import streamlit as st
from dotenv import load_dotenv

from slack_parser import parse_slack_export, get_user_list
from analyzer import analyze

load_dotenv()

st.set_page_config(page_title="Slack タスク分析", page_icon="📊", layout="wide")

st.title("📊 Slack 今週のタスク分析")
st.caption("Slack公式エクスポート（ZIP）をアップロードすると、今週のタスク状況をAIが分析します。")

# ── Sidebar: 設定 ──────────────────────────────────────────────
with st.sidebar:
    st.header("設定")

    api_key = st.text_input(
        "Anthropic API キー",
        type="password",
        value=os.getenv("ANTHROPIC_API_KEY", ""),
        help="sk-ant-... で始まるAPIキーを入力してください。",
    )

    st.divider()

    now_jst = datetime.now(tz=timezone(timedelta(hours=9)))
    monday = now_jst - timedelta(days=now_jst.weekday())
    sunday = monday + timedelta(days=6)
    st.info(
        f"**分析対象期間**\n"
        f"{monday.strftime('%Y/%m/%d')}（月）〜 {sunday.strftime('%Y/%m/%d')}（日）"
    )

# ── Main: ファイルアップロード ─────────────────────────────────
uploaded = st.file_uploader(
    "Slack エクスポート ZIP をアップロード",
    type=["zip"],
    help="Slack管理画面 > ワークスペースの設定 > インポート/エクスポート からダウンロードしたZIPファイル",
)

if not uploaded:
    st.info("ZIPファイルをアップロードしてください。")
    with st.expander("Slackエクスポートの手順"):
        st.markdown("""
1. Slack 管理画面（管理者権限が必要）を開く
2. **設定と権限 > ワークスペースの設定 > エクスポート** へ移動
3. エクスポート期間を選択して「エクスポートを開始」
4. メールで届いたリンクからZIPをダウンロード
5. このアプリにアップロード
        """)
    st.stop()

# ── ユーザー選択 ──────────────────────────────────────────────
file_bytes = uploaded.read()

with st.spinner("ZIPを解析中..."):
    try:
        user_list = get_user_list(file_bytes)
    except Exception as e:
        st.error(f"ZIPの読み込みに失敗しました: {e}")
        st.stop()

if not user_list:
    st.warning("users.json が見つかりませんでした。全ユーザーのメッセージを対象にします。")
    target_user_id = None
else:
    user_options = {"全ユーザー（自分以外も含む）": None}
    for u in user_list:
        user_options[f"{u['name']} ({u['id']})"] = u["id"]

    selected_label = st.selectbox(
        "分析対象ユーザーを選択",
        options=list(user_options.keys()),
        help="自分のアカウントを選ぶと、自分の発言のみを分析します。",
    )
    target_user_id = user_options[selected_label]

# ── メッセージ取得 ────────────────────────────────────────────
with st.spinner("メッセージを抽出中..."):
    try:
        df = parse_slack_export(file_bytes, target_user_id=target_user_id)
    except Exception as e:
        st.error(f"パースに失敗しました: {e}")
        st.stop()

if df.empty:
    st.warning("今週のメッセージが見つかりませんでした。エクスポート期間や対象ユーザーを確認してください。")
    st.stop()

col1, col2, col3 = st.columns(3)
col1.metric("メッセージ数", len(df))
col2.metric("チャンネル数", df["channel"].nunique())
col3.metric("参加ユーザー数", df["user_name"].nunique())

with st.expander("メッセージ一覧を確認"):
    st.dataframe(
        df[["timestamp", "channel", "user_name", "text"]].rename(
            columns={"timestamp": "日時", "channel": "チャンネル", "user_name": "ユーザー", "text": "メッセージ"}
        ),
        use_container_width=True,
        hide_index=True,
    )

st.divider()

# ── 分析実行 ──────────────────────────────────────────────────
extra = st.text_area(
    "追加の分析指示（任意）",
    placeholder="例: 特にリリース関連のタスクに注目してください",
    height=80,
)

if not api_key:
    st.warning("サイドバーにAnthropicのAPIキーを入力してください。")
    st.stop()

if st.button("今週のタスクを分析する", type="primary", use_container_width=True):
    with st.spinner("Claude が分析中です..."):
        try:
            result = analyze(df, api_key=api_key, extra_instruction=extra)
        except Exception as e:
            st.error(f"分析に失敗しました: {e}")
            st.stop()

    st.subheader("分析結果")
    st.markdown(result)

    st.download_button(
        label="分析結果をテキストで保存",
        data=result,
        file_name=f"slack_analysis_{datetime.now().strftime('%Y%m%d_%H%M')}.txt",
        mime="text/plain",
    )
