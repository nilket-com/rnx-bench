#define _GNU_SOURCE
#include <sys/mman.h>
#include <stdlib.h>
#include <stdio.h>
#include <omp.h>
static double *array(long n) {
    double *x;
    if(posix_memalign((void**)&x,4096,n*8)) abort();
    if(madvise(x,n*8/4096*4096,MADV_HUGEPAGE)) abort();
    return x;
}
int main(int argc, char **argv) {
    if(argc!=4) abort();
    long n=atol(argv[1]),p=atol(argv[2]);
    int nt=atoi(argv[3]);
    double *restrict x=array(n),*restrict y=array(n),*restrict z=array(n), total=0;
    for(long i=0;i<n;i++){
        x[i]=(i*37%64)*0.25-8.0;
        y[i]=(i*11%32)*0.5-8.0;
        z[i]=0.0;
    }
    __asm__ volatile(""::"r"(x),"r"(y),"r"(z):"memory");
    for(long j=0;j<p;j++){
        #pragma omp parallel num_threads(nt)
        {
            if(omp_get_num_threads()!=nt) abort();
            #pragma omp for simd schedule(static)
            for(long i=0;i<n;i++) z[i]=y[i]+0.5*x[i];
        }
        __asm__ volatile(""::"r"(z):"memory");
        total+=z[j%n];
    }
    printf("%.17g\n",total);
    free(x); free(y); free(z);
}
