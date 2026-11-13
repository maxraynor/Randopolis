const mobileMenu = document.getElementById('base-header-right-mobile');
const mobileMenuButton = document.getElementById('base-header-mobile-menu-button');

document.addEventListener('click', (event) => {
    if (!mobileMenu.contains(event.target)) {
        mobileMenu.open = false;
    }
});

document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && mobileMenu.open) {
        mobileMenu.open = false;
        mobileMenuButton.focus();
    }
});

window.addEventListener('resize', () => {
    if (mobileMenu.getClientRects().length === 0) {
        mobileMenu.open = false;
    }
});
