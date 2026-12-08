(function() {
    const sidebar = document.getElementById('sidebar');
    const mainWrapper = document.getElementById('mainWrapper');
    const menuToggle = document.getElementById('menuToggle');
    const mobileOverlay = document.getElementById('mobileOverlay');
    if (!sidebar || !menuToggle) return;

    function isMobile() { return window.innerWidth <= 768; }

    function restoreState() {
        if (!isMobile()) {
            const collapsed = localStorage.getItem('sidebar-collapsed') === 'true';
            sidebar.classList.toggle('collapsed', collapsed);
            mainWrapper.classList.toggle('sidebar-collapsed', collapsed);
        } else {
            sidebar.classList.remove('collapsed');
            mainWrapper.classList.remove('sidebar-collapsed');
        }
    }

    function toggleSidebar() {
        if (isMobile()) {
            const isOpen = sidebar.classList.toggle('mobile-open');
            mobileOverlay.classList.toggle('visible', isOpen);
        } else {
            const isCollapsed = sidebar.classList.toggle('collapsed');
            mainWrapper.classList.toggle('sidebar-collapsed', isCollapsed);
            localStorage.setItem('sidebar-collapsed', isCollapsed);
        }
    }

    menuToggle.addEventListener('click', toggleSidebar);
    mobileOverlay.addEventListener('click', toggleSidebar);

    document.querySelectorAll('.nav-item').forEach(item => {
        item.addEventListener('click', () => {
            if (isMobile() && sidebar.classList.contains('mobile-open')) {
                sidebar.classList.remove('mobile-open');
                mobileOverlay.classList.remove('visible');
            }
        });
    });

    let lastMobile = isMobile();
    window.addEventListener('resize', () => {
        const nowMobile = isMobile();
        if (nowMobile !== lastMobile) {
            sidebar.classList.remove('mobile-open');
            mobileOverlay.classList.remove('visible');
            restoreState();
            lastMobile = nowMobile;
        }
    });

    restoreState();
})();