# 17. Each skill goes by its own name

Date: 2026-12-25. Status: accepted.

## Context

Rules find skills by a list of names (decision 3). The list had 468 of them, and to keep it short many
lines held several: Vitest stood on Jest's line, S3 on that of AWS, "message queues" on RabbitMQ's. For
scores that's fine, because someone who knows one nearly knows the other. But the app also shows the
name of the line and writes it down. Someone who typed Vitest found Jest on their CV, and an ad that
wanted "message queues" seemed to ask for RabbitMQ.

A line in an ad such as "AWS (EC2, S3, RDS)" is the other side of it. As four skills it would count
four times.

## Decision

A line of `reading/skill_catalog.py` only has names that mean the same. There are some 1,200 lines now,
and about 340 of the new ones turn up in the ads that are open today.

What does instead of what is in `matching/related.py`, with a number for how much one skill is worth
where an ad asks for another:

| Worth | What it means | For example |
| --- | --- | --- |
| 1 | It comes with the other one | S3, for someone who knows AWS |
| 0.85 or more | They're too close for a gap | Jest and Vitest |
| less | Part of the points, and the job page says why | Azure, for someone who knows AWS |

An ad that names a skill in detail asks for it once. "AWS (EC2, S3, RDS)" is one wish, as firm as the
firmest line about it, and "tools for CI/CD such as Jenkins or CircleCI" is about CI/CD. The job page
still answers each name by itself, and an ad that only says EKS turns up under Kubernetes.

What people type stays theirs. A product has one right spelling, so "postgres" becomes PostgreSQL. A
kind of work has many, so NLP stays NLP. "Java 17" and "AWS (S3, EC2)" aren't on the list, and count
for the skills they name.

Many short names are everyday words somewhere. "Maven" is the stomach in Danish, "U-Boot" a submarine in
German, and "or tools" isn't OR-Tools. Such names count only with their capitals, and some of them only
next to another skill.

## Options we turned down

- A model that names the skills: too many ads for the free limits (decision 3).
- Vectors in place of the table: they can't say why one skill is worth half of another, so nobody could
  put a wrong number right.
- One line for each family, with the app remembering what was typed: the ad's words would still turn
  into another product's name, and every place that shows a skill would have to know about it.

## Consequences

A new skill needs a line of its own, and one in the table when something else nearly does. Tests hold
the two together: no name is on two lines unless its capitals tell them apart (LoRa, the radio network,
and LoRA), and whoever has a detail that's nearly the whole has the whole too.

On 1,396 open ads the rules find 14% more skills than before. For twelve made-up people the scores went
down by 0.2 points on average, and most of the large moves are ads that turn out to ask for more.

After a change to the list raise `READER_VERSION`, and after one to the table `SCORER_VERSION`.
