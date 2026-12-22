// Example: a program statically linked against the AWS-LC FIPS libcrypto.
//
// The FIPS module's constructor runs before main(): it HMACs the module's own
// code and read-only data, compares that with the value injected at build
// time, then runs the known-answer self-tests. If either fails the process is
// aborted, so main() below is never reached.

#include <stdio.h>
#include <string.h>

#include <openssl/crypto.h>
#include <openssl/sha.h>

int main(void) {
  printf("main() reached: integrity check and self-tests already passed\n");
  printf("library:     %s\n", OpenSSL_version(OPENSSL_VERSION));
  printf("module:      %s\n", FIPS_module_name());
  printf("FIPS_mode(): %d\n", FIPS_mode());

  // The checks can also be re-run on demand.
  printf("BORINGSSL_integrity_test(): %d\n", BORINGSSL_integrity_test());
  printf("BORINGSSL_self_test():      %d\n", BORINGSSL_self_test());

  const char *msg = "hello";
  uint8_t digest[SHA256_DIGEST_LENGTH];
  SHA256((const uint8_t *)msg, strlen(msg), digest);
  printf("SHA-256(\"%s\") = ", msg);
  for (size_t i = 0; i < sizeof(digest); i++) {
    printf("%02x", digest[i]);
  }
  printf("\n");
  return 0;
}
