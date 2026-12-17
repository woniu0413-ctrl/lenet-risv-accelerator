// Experimental only. The 16 KiB DTCM fits two channel buffers, not two layers.
// Products and partial sums fit INT32 for the repository's verified parameters.
static int measure(int second) {
    const int8_t *x=(const int8_t *)(second ? pool1_input : input_input);
    const int8_t *w=second ? conv2_weight : conv1_weight;
    const int32_t *b=second ? conv2_bias : conv1_bias;
    unsigned ch=second?6:1, h=second?12:28, out=second?16:6;
    unsigned side=h-4, area=side*side, size=ch*h*h;
    unsigned begin=ticks();
    LENET_CONTROL=CLEAR;
    LENET_BANK=0;
    LENET_DATA_ADDR=0;
    for(unsigned i=0;i<size;i++) LENET_DATA_WRITE=(uint8_t)x[i];
    unsigned start=ticks();
    if(!run_layer(0,5+second,0)) return 0;
    unsigned kernel=ticks()-start;
    LENET_BANK=1;
    LENET_DATA_ADDR=0;
    unsigned total=ticks()-begin, sw=0;
    for(unsigned o=0;o<out;o++) {
        begin=ticks();
        for(unsigned i=0;i<area;i++) got[i]=(int32_t)LENET_DATA_READ;
        total+=ticks()-begin;
        begin=ticks();
        for(unsigned y=0;y<side;y++) for(unsigned col=0;col<side;col++) {
            int32_t a=b[o];
            for(unsigned c=0;c<ch;c++) for(unsigned u=0;u<5;u++)
                for(unsigned v=0;v<5;v++)
                    a+=(int32_t)x[(c*h+y+u)*h+col+v]*w[(o*ch+c)*25+u*5+v];
            ref[y*side+col]=a;
        }
        sw+=ticks()-begin;
        for(unsigned i=0;i<area;i++) if(ref[i]!=got[i]) return 0;
    }
    if(LENET_STATUS!=DONE || !kernel || !total) return 0;
    puts(second?"CONV2":"CONV1");
    number(sw); number(kernel); number(total); number(layer_cycles[0][5+second]);
    return sw/total>=10;
}
