# H02A — country-boundary deflate correspondence

TASK: H02A. Human approved H02 option 1 on 2026-10-28: continue calendar
qualification evidence only. This checkpoint closes one previously open binary
correspondence. It does not promote the calendar, create an issuer, change a
dependency, or implement SLA.

STATUS: **PASS_WITH_LIMITATIONS** for the 60×30 boundary correspondence only.
Full calendar qualification remains FAIL. H02 remains incomplete.

## What was compared

The retained sdist `opening_hours_py-2.1.4.tar.gz`, SHA-256
`d81e43909b89aaaa8a946024540bbae523d028be5e81f789b88216e1ce44117a`,
contains `opening-hours/build.rs`. With `auto-country`, that script writes
`country_boundaries::BOUNDARIES_ODBL_60X30` through `flate2::write::DeflateEncoder`
at `Compression::best()`. The constant is `include_bytes!` of
`data/boundaries60x30.ser` in country-boundaries 1.2.0.

The `data/boundaries60x30.ser` member in the crate archive and its notice copy are
byte-identical: 302,177 bytes, SHA-256
`aaab80c67007f7881bfa7f9758a83c3e28b1fde381f66f43f2d64fb3786f36a4`.
The containing `country-boundaries-1.2.0.crate` archive is a separate artifact:
761,644 bytes, SHA-256
`8a949524fd9d83cd48e5046cd6212c1e533477d376b82570b6c0bcc4c6775625`.

Both official wheels were checked without executing them:

| Wheel | SHA-256 |
| --- | --- |
| `opening_hours_py-2.1.4-cp310-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl` | `59dcc24d58d4e22557a10ae3318f313ab9d9f8b5b0cff51dfe7cd4f09b386924` |
| `opening_hours_py-2.1.4-cp310-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl` | `8a2d3463cae34b6b2384192b81394b14dc979f9be0a6fac5f8b9cc9ec4e1720c` |

Each module contains one raw-DEFLATE member in `.rodata`. The two members are
byte-identical: 188,649 bytes, SHA-256
`c3c86972678b12e40746f29a5f043089b95822ad1827fa6e891083699a1fc764`.
Inflating either member with a raw-DEFLATE decoder returns exactly the 302,177-byte
source above. Python zlib's own compressor does not reproduce those compressed
bytes; the correspondence is the inflate result, not a claim that one compressor
implementation emitted the wheel.

| Module | SHA-256 | Member file offset |
| --- | --- | --- |
| ARM64 `opening_hours.abi3.so` | `489de23b90f9103083c9440e682530f1d287ea5a3ccc7be50addfba79d6fc46c` | `0x1d0468` |
| AMD64 `opening_hours.abi3.so` | `4655c7a6d0e1d2819314423986548ad044c3707296da6d746bf04bb186aa2952` | `0xe14a8` |

The ARM64 symbol table names `country_boundaries` readers and
`try_from_coords` / `BOUNDARIES`. It contains no symbol names for the six UNIC
0.9.0 crates. Absent names do not prove those bytes are absent when inlined, and
do not decide the unmaintained-notice disposition.

## Still open

License disposition remains unapproved. The candidate record still has no using
entity, recipient, ACSL section 7 decision, derivative-database scope, or
data-offer channel. This correspondence shows the 60×30 ODbL bytes are inside
both wheels; it does not say that delivery is permitted.

No security exception was accepted. Remaining advisory entries still need
member, function, and input classification. No governed calendar issuer exists.
Native AMD execution and delivery mirrors stay outside this checkpoint. SLA
runtime was not implemented, and the live TEST environment was not changed.
