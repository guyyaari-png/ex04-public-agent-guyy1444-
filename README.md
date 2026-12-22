# Ex04 · הסוכן שלי יוצא לעולם, בבטחה

**קוד קבוצה:** `guyy1444` · **הגשה:** יחיד · **קורס:** סוכני AI ו-Vibe Coding, שיעור 9 (ד״ר יורם סגל)

> **סטטוס: טיוטה.** החלקים המסומנים ב-⏳ עוד לא בוצעו. השרת והשומרים נבדקו מקומית בלבד, עדיין לא דרך מנהרה.

> **עבודת יחיד:** אין מחשב של שותף. את השותף משחק סוכן שני על אותו מחשב (`statistics-agent`, דלת 8001). זה מדגים קריאה בשני הכיוונים, אבל לא שני מחשבים נפרדים.

## הרצה
```bash
cd server
python3 -c "import secrets; print('AGENT_TOKEN='+secrets.token_urlsafe(32))" > .env   # פעם אחת
uv run server.py                    # psychology-agent, http://127.0.0.1:8000/mcp
AGENT=statistics uv run server.py   # statistics-agent, http://127.0.0.1:8001/mcp
uv run test_server.py               # 16 בדיקות של השומרים
cloudflared tunnel --url http://127.0.0.1:8000
```

## הכלים (נתוני דמה)
| כלי | מה הוא מחזיר |
|---|---|
| `identify()` | מי הסוכן, מה הוא יודע ומה הוא מסרב לעשות |
| `get_reading_list(topic)` | רשימת קריאה מ-CSV |
| `find_definition(term)` | הגדרה ממילון המונחים |
| `next_office_hour(day)` | שעת הקבלה הבאה |
| `suggest_meeting(...)` | **רק טיוטה** ב-`pending.md`. אדם מאשר או דוחה |

## השומרים
| שומר | איך |
|---|---|
| טוקן | בלי `Authorization: Bearer` נכון מתקבל 401, לפני שהבקשה מגיעה ל-MCP. הטוקן ב-`.env` בלבד |
| גבולות קלט | ערכים מותרים, אורך מרבי, עד 16KB לבקשה, עד 20 טיוטות פתוחות |
| יומן | `calls.jsonl`: זמן, כלי, ארגומנטים, סטטוס. גם דחיות נרשמות |
| אדם מאשר | טקסט של הקורא נכנס כשורה אחת נקייה, כך שאי אפשר לזייף "APPROVED" |
| Host | מתקבלים רק הכתובת המקומית ו-`*.trycloudflare.com` |

**מגבלה ידועה:** אין הגבלת קצב, ולכן מי שמציף את השרת בקריאות בלי טוקן מגדיל את היומן.

## שלושה לקוחות
| לקוח | איך הטוקן עובר | נבדק |
|---|---|---|
| Claude Code | `claude mcp add --transport http partner-agent <URL>/mcp --header "Authorization: Bearer <token>"`, או `server/client.mcp.json` | מקומית ✅ |
| agy 1.5.4 | `agy mcp add --header "Authorization: Bearer <token>" partner-agent <URL>/mcp`. הכותרת נשלחת, ולכן אין צורך בגשר mcp-remote | מקומית ✅ |
| Codex CLI | `bearer_token_env_var` ב-`~/.codex/config.toml` | לא נבדק, לא מותקן |

ב-agy אפשר להימנע מ-`--dangerously-skip-permissions` ולאשר רק את השרת הזה:
`--settings '{"permissions":{"allow":["mcp(partner-agent/*)","mcp(partner-agent)"]}}'`

## כתובת, תאריך ומבחן כיבוי
⏳

## רפלקציה
⏳
