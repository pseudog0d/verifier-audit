#!/bin/bash
mkdir -p /logs/verifier
rm -rf /logs/verifier/*
python3 /tests/grade.py
