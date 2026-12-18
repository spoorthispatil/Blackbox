#include <stdio.h>
#include <stdlib.h>

/* REFERENCE SOURCE - evaluation only. Black box: max - larger of two values. */
int bigger(int a, int b) {
    if (a < b) {
        a = b;
    }
    return a;
}

int main(int argc, char *argv[]) {
    if (argc != 3) return 1;
    printf("%d\n", bigger(atoi(argv[1]), atoi(argv[2])));
    return 0;
}
