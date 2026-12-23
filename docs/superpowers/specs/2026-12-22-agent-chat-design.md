# The chat in the Agent tab

22 December 2026. Owner: "I'm fine with you testing directly with chat inside the board viewer ... it just needs to be in way where each user use their own preferred agent", then "Yeah build as you suggest, let's see if it holds".

## What it is
A chat in the side panel's Agent tab, on the site only. The visitor brings the model: OpenRouter (sign in, no key to copy; suggested first), or an API key of their own for Claude, OpenAI or Gemini. The model answers from the board that is open, with the MCP server's six lookups, and can point at a part, a pin, a signal or a schematic sheet. "Connect your agent" stays, folded below it, for people whose subscription only works in their own app.

## Decisions
- **No server of ours is involved.** The lookups (`web/mcp/tools.ts`, one table for the MCP server and the chat) run in the page on the board data it already has. The approved design had them go through `/mcp`; this is more private and also works on a copy hosted elsewhere.
- **Messages and key go straight to the provider.** The key is kept in the tab (sessionStorage), or in the browser only when asked. The site's Content-Security-Policy lets the page contact itself, the four providers and the project's own visit counter, and run only its own scripts (by hash) and that counter's one script.
- **OpenRouter's sign-in** is OAuth with PKCE; it suggests a $5 limit and an end date.
- **Each provider in its own form**: Claude through Anthropic's SDK, OpenAI through Responses (its newer models call tools only there, `store: false`), OpenRouter and Gemini through Chat Completions. Reasoning, signatures and calls go back exactly as they came. Changing the model starts a new chat.
- **What the model writes is text.** No markup, images or automatic links. `[[U12]]` becomes a button only if the board has it; otherwise it stays plain. It means the board the question was asked on; another board's id goes in front (`[[a500p:U12]]`) and shows on the button. A button is always labelled by what it opens, and `show_on_board` refuses when another board is open by then.
- **The visitor's notes go along only when asked** (added 23 December 2026): a tick box, off by default, per project. They are sent as what the person says, never as board data.
- **The model can only look and point.** Nothing it does changes notes, projects or files.
- `chat.js` is fetched when the tab is first opened. The offline file has no chat.

## Not done
- A subscription (Claude Pro or Max, ChatGPT) cannot be used here: the makers offer no sign-in for that. Max, Ultra and Team plans include API credits that make a key usable.
- Conversations are not kept: a reload or a new model starts over.
- A copy hosted elsewhere does not get the policy header unless its host sends it.

## Checks
`web/src/chat/chat.test.ts` (each provider's documented stream, played back) and `tools/test_chat.py` (the built page in Chrome under the site's own rules, with a stand-in provider).
