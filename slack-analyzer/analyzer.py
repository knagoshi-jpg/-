import anthropic
import pandas as pd


SYSTEM_PROMPT = """あなたは優秀なプロジェクトマネージャーです。
Slackのメッセージ履歴を分析して、今週のタスク状況をわかりやすくまとめてください。

以下の観点で分析してください：
1. **完了したタスク** - 今週完了・達成したと思われる作業
2. **進行中のタスク** - 現在取り組んでいる・引き続き対応が必要な作業
3. **未対応・ペンディング** - 返答待ちや対応が遅れているもの
4. **重要なコミュニケーション** - 意思決定、合意事項、重要な議論
5. **来週に向けたアクションアイテム** - 来週対応すべきと思われる事項

分析は日本語で、箇条書きを使って読みやすくまとめてください。
メッセージから読み取れる事実に基づいて分析し、推測は推測として明示してください。"""


def build_message_text(df: pd.DataFrame) -> str:
    lines = []
    for _, row in df.iterrows():
        ts = row["timestamp"].strftime("%m/%d %H:%M")
        lines.append(f"[{ts}] #{row['channel']} {row['user_name']}: {row['text']}")
    return "\n".join(lines)


def analyze(df: pd.DataFrame, api_key: str, extra_instruction: str = "") -> str:
    client = anthropic.Anthropic(api_key=api_key)

    message_text = build_message_text(df)
    week_label = df["timestamp"].iloc[0].strftime("%Y年第%W週") if not df.empty else "今週"

    user_content = f"""以下は{week_label}のSlackメッセージ履歴です（{len(df)}件）。

---
{message_text}
---

上記のメッセージを分析して、今週のタスク状況をまとめてください。"""

    if extra_instruction.strip():
        user_content += f"\n\n追加指示: {extra_instruction.strip()}"

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_content}],
    )

    return response.content[0].text
