# ReliefDesk — medical casualty answer guard

This patch addresses the following Phase 2 incident Q&A failure:

- Question: `How many people were injured at Pine School?`
- Before: Ollama classified it as `people`, and the answer incorrectly returned the `12 families` affected quantity.
- After: Every question still invokes `ollama.chat()`, but a deterministic injury/death-question guard routes casualty questions to `casualties`. The existing structured incident record lacks a separate, reliable casualty-count field, so the app explicitly says the casualty count is unknown rather than reusing generic affected quantities.

## Apply locally

Stop `chat_server.py` with Control+C, then from the `rd-phase3-chat` folder:

```sh
unzip -o ~/Downloads/reliefdesk_chat_injury_fix.zip -d .
python3 -m unittest discover -s tests -v
python3 chat_server.py
```

Reload the browser at `http://127.0.0.1:8000` and repeat both the injury and general-families questions. `data/posts.json` is untouched by the patch.

The ZIP replaces `chat_server.py` and adds `tests/test_casualty_questions.py`; no UI or Phase 2 files are changed.
