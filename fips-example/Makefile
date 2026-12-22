AWSLC ?= ../aws-lc
BUILD ?= $(AWSLC)/build-fips

fips_check: fips_check.c $(BUILD)/crypto/libcrypto.a
	$(CC) -O2 -Wall -I$(AWSLC)/include -o $@ $< $(BUILD)/crypto/libcrypto.a -lpthread

# A copy with one byte of the FIPS module corrupted, to show the check failing.
fips_check_broken: fips_check
	cd $(AWSLC) && go run util/fipstools/break-hash.go $(CURDIR)/fips_check $(CURDIR)/$@
	chmod +x $@

clean:
	rm -f fips_check fips_check_broken
.PHONY: clean
