#include <stdio.h>
#include <stdlib.h>

/* REFERENCE SOURCE - used only by the evaluation module (naming / BLEU / summary
 * quality). The application itself treats the compiled binary as a black box. */
int calc(int a, int b) {
    int t = a * b;
    if (t > 1000)
        t = t - (t * 10 / 100);
    return t;
}

int main(int argc, char *argv[]) {
    if (argc != 3) return 1;
    printf("%d\n", calc(atoi(argv[1]), atoi(argv[2])));
    return 0;
}
