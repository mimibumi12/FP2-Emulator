// Local two-process virtual wiring. Single writer per signal; no host devices.
#include <sys/mman.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
typedef struct {
    uint32_t request, ready;
    uint32_t requests, sampled_requests, ready_edges, sampled_ready;
    uint32_t rx_live, spi_enabled, transactions, duplex, reads;
    uint32_t arm_byte, sub_byte, armed;
    uint32_t arm_seen, sub_seen;
    uint32_t arm_received, sub_received, paired_aa;
    // USIO7 FIFO groups up to four consecutive clocks per handshake.
    // Little-endian packing puts the first on-wire byte at bit 0.
    uint32_t arm_word, sub_word, clocks;
    // Written only when the RX CPU samples PA4, not by the poll timer.
    uint32_t rx_request_sampled;
    // PE1 notifications can be shorter than one ARM-side polling interval.
    uint32_t rx_event_pulses, usb_ports;
} FP2Wire;
G_STATIC_ASSERT(sizeof(FP2Wire)==25*sizeof(uint32_t));
static FP2Wire *wire;

static void open_wire(void)
{
    if (!getenv("FP2_LINK")) return;
    int fd=open("wires",O_RDWR|O_NOFOLLOW);
    struct stat st;
    if (fd<0 || fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_size!=4096) {
        fprintf(stderr,"Missing local wire page\n");
        exit(2);
    }
    void *page=mmap(NULL,4096,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    close(fd);
    if(page==MAP_FAILED) exit(2);
    wire=page;
}
#define wire_read(field) __atomic_load_n(&wire->field,__ATOMIC_ACQUIRE)
#define wire_set(field,x) __atomic_store_n(&wire->field,x,__ATOMIC_RELEASE)
#define wire_count(field) __atomic_fetch_add(&wire->field,1,__ATOMIC_RELEASE)
