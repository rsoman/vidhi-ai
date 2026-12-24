# Walkthrough: PR <number>, <title>

For the owner. It explains the logic at the level of the feature, so a reader can follow and
question the design. It never goes through the code file by file, class by class or function by
function. One coherent story, never split into "your code" and "my code".

## What you can do now

Two or three sentences: what the user can do now, and which ACs it delivers.

## How it works

The logic step by step, at the level of the feature, with a diagram (a Mermaid block).

## Decisions and trade-offs

What was decided, what else was possible, and what is given up.

## What could break it

The future changes that would make this fail or need a rewrite, and whether they are handled.

## Tests

Which behaviour the tests cover, by AC, and what the red evidence showed.

## Asks for you

Decisions, risks or follow-ups that need the owner. None? Say so.

## Where to look

At most 10 files, one line each.

- `<path>`: why it matters.

<!-- harness-walkthrough v1 project=<id> head=<the full 40-character head sha> -->
