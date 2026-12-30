// SPDX-License-Identifier: GPL-2.0-or-later
// 2000.bin's RAM-resident RX flash driver. The updater uses the 128 KiB
// code region of this emulator, with 1 KiB erase and 4 byte programming.
#include "system/address-spaces.h"

#define FP2_RX_FLASH_MODEL 1
#define RX_CODE_SIZE 0x20000u
#define RX_CODE_ADDR 0xfffe0000ULL
#define RX_DATA_SIZE 0x2000u
#define RX_DATA_ADDR 0x00100000ULL
static uint8_t rx_fcu[0x100];
static int rx_flash_fd=-1,rx_data_fd=-1;

// Data flash is a separate 8 KiB array in 2000.bin. The RX62N board
// already maps a ROM at 0x100000, so ordinary CPU loads use the same
// backing bytes as the controller. Never synthesize settings or flags.
static void rx_data_reload(void *unused)
{
    static bool initialized;
    uint8_t data[RX_DATA_SIZE];
    if (rx_data_fd<0) {
        if (initialized) return;
        memset(data,0xff,sizeof(data));
    } else if (pread(rx_data_fd,data,sizeof(data),0)!=sizeof(data)) {
        error_report("RX: unable to load data flash");
        exit(1);
    }
    if (address_space_write_rom(&address_space_memory,RX_DATA_ADDR,
                                MEMTXATTRS_UNSPECIFIED,data,sizeof(data))!=MEMTX_OK) {
        error_report("RX: unable to map data flash");
        exit(1);
    }
    initialized=true;
}

static void rx_flash_reload(void *unused)
{
    memset(rx_fcu,0,sizeof(rx_fcu));
    if (rx_flash_fd>=0) {
        g_autofree uint8_t *image=g_malloc(RX_CODE_SIZE);
        if (pread(rx_flash_fd,image,RX_CODE_SIZE,0)!=RX_CODE_SIZE ||
            address_space_write_rom(&address_space_memory,RX_CODE_ADDR,
                                    MEMTXATTRS_UNSPECIFIED,image,RX_CODE_SIZE)!=MEMTX_OK) {
            error_report("RX: unable to restore virtual code flash");
            exit(1);
        }
    }
}

static bool rx_flash_store(bool df,unsigned off,const uint8_t *data,size_t len)
{
    int fd=df ? rx_data_fd : rx_flash_fd;
    if (fd>=0 && pwrite(fd,data,len,off)!=(ssize_t)len) {
        return false;
    }
    return address_space_write_rom(&address_space_memory,(df ? RX_DATA_ADDR : RX_CODE_ADDR)+off,
                                   MEMTXATTRS_UNSPECIFIED,data,len)==MEMTX_OK;
}

static uint8_t rx_flash_execute(uint8_t cmd)
{
    unsigned start=lduw_le_p(rx_fcu+0x82)|((rx_fcu[0x84]&15u)<<16);
    unsigned last=lduw_le_p(rx_fcu+0x86)|((rx_fcu[0x88]&15u)<<16);
    // 2000.bin +0x2265 and +0x22f3 use FENTRYR=0x80 with the
    // data address minus 0xf000. Code flash uses offset +0x60000.
    unsigned mode=lduw_le_p(rx_fcu+0xb2);
    bool df=mode==0x80;
    unsigned begin=df ? 0xf1000 : 0x60000;
    unsigned end=begin+(df ? RX_DATA_SIZE : RX_CODE_SIZE);
    unsigned unit=df ? 1 : 4;
    uint64_t base=df ? RX_DATA_ADDR : RX_CODE_ADDR;
    if ((!df && mode!=1) || start<begin || start>=end) return 0x10;
    unsigned off=start-begin;
    if (cmd==0x83) {
        if (last<start || last>=end) return 0x10;
        uint8_t data[1024];
        for (unsigned i=0; i<=last-start; i+=sizeof(data)) {
            unsigned n=MIN(sizeof(data),last-start+1-i);
            if (address_space_read(&address_space_memory,base+off+i,
                    MEMTXATTRS_UNSPECIFIED,data,n)!=MEMTX_OK) return 0x10;
            for (unsigned j=0;j<n;j++) if (data[j]!=0xff) return 8;
        }
        return 0;
    }
    if (cmd==0x84) {
        if ((off&1023) || last!=start+1023) return 0x10;
        uint8_t erased[1024];
        memset(erased,0xff,sizeof(erased));
        if (!rx_flash_store(df,off,erased,sizeof(erased))) return 1;
        fprintf(stderr,"RX%s_ERASE %08x 1024\n",df?"_DATA":"",(uint32_t)(base+off));
        return 0;
    }
    if (cmd==0x81 && !(off&(unit-1))) {
        uint8_t current[4];
        if (address_space_read(&address_space_memory,base+off,
                    MEMTXATTRS_UNSPECIFIED,current,unit)!=MEMTX_OK) return 2;
        for (unsigned i=0;i<unit;i++) {
            if ((current[i]&rx_fcu[0x8c+i])!=rx_fcu[0x8c+i]) return 2;
        }
        if (!rx_flash_store(df,off,rx_fcu+0x8c,unit)) return 2;
        if (!df && (off&1023)==1020)
            fprintf(stderr,"RX_PROGRAM_END %08x\n",(uint32_t)(base+off));
        if (df && !(off&1023))
            fprintf(stderr,"RX_DATA_PROGRAM %08x\n",(uint32_t)(base+off));
        return 0;
    }
    return 0x10;
}

static uint64_t rx_flash_read(void *opaque,hwaddr addr,unsigned size)
{
    return ldn_le_p(rx_fcu+addr,size);
}
static void rx_flash_write(void *opaque,hwaddr addr,uint64_t val,unsigned size)
{
    if (addr==0xb2) {
        // FENTRYR accepts 16-bit writes and reads back the selected mode.
        if (size==2 && (val==0xaa00 || val==0xaa01 || val==0xaa80)) {
            stw_le_p(rx_fcu+addr,val&255);
        }
        return;
    }
    if (addr==0x8a || addr==0x8b) return;
    stn_le_p(rx_fcu+addr,size,val);
    if (addr==0x89 && (val&1)) {
        rx_fcu[0x8a]=rx_fcu[0x8b]=0;
    } else if (addr==0x85 && size==1) {
        // Synchronous model. The firmware must clear FCR before its next
        // command. Return FRDY only after handling the requested transfer.
        if (!val) {
            rx_fcu[0x8b]=0;
        } else {
            rx_fcu[0x8a]=rx_flash_execute(val);
            rx_fcu[0x8b]=0x40;
            if (rx_fcu[0x8a])
                fprintf(stderr,"RX_FLASH_ERROR cmd=%02x status=%02x\n",(unsigned)val,rx_fcu[0x8a]);
        }
    }
}
static const MemoryRegionOps rx_flash_ops={
    .read=rx_flash_read,.write=rx_flash_write,.endianness=DEVICE_LITTLE_ENDIAN,
    .valid={.min_access_size=1,.max_access_size=4},
};

static int rx_flash_open(const char *variable, unsigned bytes)
{
    const char *path=getenv(variable);
    if (!path) return -1;
    struct stat st;
    int fd=*path=='/' ? open(path,O_RDWR|O_NOFOLLOW|O_NONBLOCK) : -1;
    if (fd<0 || fstat(fd,&st) || !S_ISREG(st.st_mode) ||
        st.st_nlink!=1 || st.st_size!=bytes) {
        error_report("RX: invalid %s image",variable);
        exit(1);
    }
    return fd;
}

static void rx_flash_init(MemoryRegion *sysmem)
{
    rx_flash_fd=rx_flash_open("RX_FLASH",RX_CODE_SIZE);
    rx_data_fd=rx_flash_open("RX_DATA_FLASH",RX_DATA_SIZE);
    qemu_register_reset_nosnapshotload(rx_data_reload,NULL);
    MemoryRegion *flash=g_new0(MemoryRegion,1);
    memory_region_init_io(flash,NULL,&rx_flash_ops,NULL,"fp2-fcu",sizeof(rx_fcu));
    memory_region_add_subregion(sysmem,0x7fff00,flash);
    MemoryRegion *mode=g_new0(MemoryRegion,1);
    memory_region_init_ram(mode,NULL,"fp2-flash-mode",0x100,&error_fatal);
    memory_region_add_subregion(sysmem,0x7fc000,mode);
}
