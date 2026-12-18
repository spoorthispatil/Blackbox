#include <stdio.h>
#include <stdlib.h>

/* REFERENCE SOURCE - evaluation only. Black box: totals - sum of 0..n-1. */
int total(int n) {
    int i;
    int sum = 0;
    for (i = 0; i < n; i = i + 1) {
        sum = sum + i;
    }
    return sum;
}

int main(int argc, char *argv[]) {
    if (argc != 2) return 1;
    printf("%d\n", total(atoi(argv[1])));
    return 0;
}
