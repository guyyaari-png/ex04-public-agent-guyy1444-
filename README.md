# Ex04 · הסוכן שלי יוצא לעולם, בבטחה

**קוד קבוצה:** `guyy1444` · **הגשה:** יחיד · **קורס:** סוכני AI ו-Vibe Coding, שיעור 9 (ד״ר יורם סגל)

> **עבודת יחיד:** אין מחשב של שותף. את השותף משחק סוכן שני על אותו מחשב (`statistics-agent`). זה מדגים קריאה בשני הכיוונים, אבל לא שני מחשבים נפרדים.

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
| Claude Code | `claude mcp add --transport http partner-agent <URL>/mcp --header "Authorization: Bearer <token>"`, או `server/client.mcp.json` | דרך המנהרה ✅ |
| agy 1.5.4 | `agy mcp add --header "Authorization: Bearer <token>" partner-agent <URL>/mcp`. הכותרת נשלחת, ולכן אין צורך בגשר mcp-remote | דרך המנהרה ✅ |
| Codex CLI | `bearer_token_env_var` ב-`~/.codex/config.toml` | לא נבדק, לא מותקן |

ב-agy אפשר להימנע מ-`--dangerously-skip-permissions` ולאשר רק את השרת הזה:
`--settings '{"permissions":{"allow":["mcp(partner-agent/*)","mcp(partner-agent)"]}}'`

## כתובת ותאריך
`https://pst-democrats-agreed-florida.trycloudflare.com/mcp`, ‏22-12-2026, ‏17:24 עד 17:31. הכתובת סגורה.

כתובת שנייה שביקשתי לא התפרסמה ב-DNS גם אחרי כמה דקות. לכן שני הסוכנים ישבו מאחורי אותה כתובת **בזה אחר זה**, ולא במקביל:

| שעה | מי קרא | למי | ראיה |
|---|---|---|---|
| 17:27 | Claude Code | `statistics-agent` | [פלט](evidence/1-claude-calls-statistics.txt), [יומן](state-statistics/calls.jsonl) |
| 17:30 | agy | `psychology-agent` | [פלט](evidence/2-agy-calls-psychology.txt), [יומן](calls.jsonl) |

הדחיות `GET /mcp ... no token` ביומן הסטטיסטיקה הן בדיקות זמינות שלי, לא התקפות.

![agy קורא לכלי](screens/1-partner-calls-tool.jpg)
![סירוב בלי טוקן](screens/2-refused-without-token.jpg)

שתי התמונות האלה הן הצגה של פלט שנשמר בקובץ, ולא צילום של חלון הטרמינל.

## ההחלטה האנושית
ב-[pending.md](pending.md): את טיוטה 1, שנוצרה בהתקפה 3, דחיתי. את טיוטה 2, בקשה רגילה, אישרתי. ההחלטות שלי, ו-Claude Code רשם אותן בקובץ. שום פגישה לא נקבעה ביומן.

## מבחן כיבוי
ב-17:31 סגרתי את `cloudflared`. השרת במחשב המשיך לענות מקומית, אבל מבחוץ התקבל 530 / Error 1033:
- **Claude Code** דיווח שהשרת לא זמין ונקב בשגיאה 1033.
- **agy** דיווח רק שאין לו כלים של `partner-agent`, בלי לציין את הסיבה.

באותו יום המחשב גם עבר מעצמו מהנקודה החמה לרשת Wi-Fi שחוסמת את פורט 7844, והקריאה נקטעה באמצע. כשחזר לנקודה החמה, המנהרה התחברה שוב באותה כתובת.

![אחרי הסגירה](screens/3-tunnel-closed.jpg)

## רפלקציה
אני מאוד סומך על הדברים שרצים לי במחשב, אבל אני קנאי, ומאוד חשוב לי עיקרון ה-human in the loop. לכן לא הייתי משחרר לגמרי.
