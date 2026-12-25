# RPC, REST, and gRPC field note figures

Five original figures in English and Simplified Chinese accompany
`src/content/field-notes/rpc-rest-and-grpc.md` and its translation in
`src/content/translations/field-notes/rpc-rest-and-grpc.md`. Both language versions
come from one layout in `generate.py`, which reuses the canvas, outlined text,
and overflow checks of `../server-sent-events/generate.py`.

Run from `site/`:

```sh
python scripts/illustrations/rpc-rest-and-grpc/generate.py <font folder>
node scripts/illustrations/rpc-rest-and-grpc/render-social.mjs
```

The font folder and Python packages are described in
`../server-sent-events/README.md`. The first command writes
`public/images/field-notes/rpc-rest-and-grpc/<figure>-{en,zh}.svg`. The second uses
the installed Playwright Chromium and writes the 1200x630 share cards
`public/social/rpc-rest-and-grpc.png` and `public/social/rpc-rest-and-grpc.zh-CN.png`.

| Figure | File | Article section |
| --- | --- | --- |
| 1 | `call-outcomes` | The call that stops being local |
| 2 | `http-exchange` | A resource request from end to end |
| 3 | `grpc-on-http2` | A gRPC call from end to end |
| 4 | `deadline-budget` | Deadlines, cancellation, and retries |
| 5 | `boundary-choice` | Choosing for one boundary |
