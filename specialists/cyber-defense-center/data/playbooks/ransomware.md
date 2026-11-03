# Playbook: Encryption on a server (ransomware-like)

## 1. Confirm
Thousands of files changed in minutes on one server, often after lateral movement from a laptop.

## 2. Contain
Isolate the affected server first; it stops the spread. Isolating a whole network is a last resort because it stops the business. A server that drives production needs senior approval to isolate.

## 3. Recover
Restore from the last good backup. If the backup is old, plan a rebuild and inform production planning about the downtime.

## 4. Report
A production stop can be a significant incident under NIS2: start the early-warning clock.
