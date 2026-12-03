# Vendored charts

uPlot 1.6.31, MIT licence, https://github.com/leeoniya/uPlot, fetched from
https://unpkg.com/uplot@1.6.31/dist/ on 2026-12-06. It is served from this
folder, so the app needs no network.

| File | sha256 |
|---|---|
| `uPlot.iife.min.js` | `2d27e8ad3d228164525ce213f9dc716f39b4e3aee0cc773fb3491c96cf4921a2` |
| `uPlot.min.css` | `df630c6a8d6f8eeaff264b50f73ce5b114f646ffd9a0bb74f049b0a00135fa04` |

The adapter that uses it is `../charts.js`; it reports the same version on every
chart (`data-uplot`), and `tests/test_charts_uplot.py` fails when the header
comment, this table and that constant disagree.

MIT licence, as stated by the project:

> Permission is hereby granted, free of charge, to any person obtaining a copy of
> this software and associated documentation files (the "Software"), to deal in
> the Software without restriction, including without limitation the rights to
> use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of
> the Software, and to permit persons to whom the Software is furnished to do so,
> subject to the following conditions: the above copyright notice and this
> permission notice shall be included in all copies or substantial portions of
> the Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND.
