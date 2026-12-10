.POSIX:
CC = cc
CFLAGS = -std=c11 -O2 -Wall -Wextra -Werror -Wpedantic
QCC = qcc
QNX_VARIANT = gcc_ntox86_64

all: build/linepulse-host
build/linepulse-host: src/linepulse.c
	mkdir -p build
	$(CC) $(CFLAGS) -o $@ src/linepulse.c

qnx: build/linepulse-qnx
build/linepulse-qnx: src/linepulse.c
	mkdir -p build
	$(QCC) -V$(QNX_VARIANT) $(CFLAGS) -o $@ src/linepulse.c

demo-host: build/linepulse-host
	mkdir -p build/host-evidence
	./build/linepulse-host --run baseline > build/host-evidence/baseline.csv
	./build/linepulse-host --run stall > build/host-evidence/stall.csv
	python3 tools/compare.py build/host-evidence/baseline.csv build/host-evidence/stall.csv --out build/host-evidence/report.html

test: build/linepulse-host
	python3 -m unittest discover -s tests -v

clean:
	rm -rf build
