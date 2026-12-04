// Meeting photo viewer. Progressive enhancement: without JavaScript each
// thumbnail is a normal link to the full-size image.
(() => {
    const gallery = document.querySelector('[data-fg-gallery]');
    const dialog = document.querySelector('[data-fg-lightbox]');
    if (!gallery || !dialog || typeof dialog.showModal !== 'function') return;
    const items = [...gallery.querySelectorAll('a.fg-gallery-item')];
    const image = dialog.querySelector('[data-role="image"]');
    const caption = dialog.querySelector('[data-role="caption"]');
    const counter = dialog.querySelector('.fg-lightbox-counter');
    const download = dialog.querySelector('[data-action="download"]');
    let index = 0;
    let opener = null;
    let touchStart = null;

    const preload = position => {
        const item = items[(position + items.length) % items.length];
        if (item) new Image().src = item.dataset.full;
    };

    const show = position => {
        index = (position + items.length) % items.length;
        const item = items[index];
        const thumb = item.querySelector('img');
        image.removeAttribute('src');
        image.width = Number(item.dataset.width) || 2048;
        image.height = Number(item.dataset.height) || 1365;
        image.alt = thumb?.alt || '';
        image.src = item.dataset.full;
        const text = [item.dataset.caption, item.dataset.credit ? `Photo: ${item.dataset.credit}` : ''].filter(Boolean).join(' - ');
        caption.textContent = text;
        caption.hidden = !text;
        counter.textContent = `${index + 1} / ${items.length}`;
        download.href = item.dataset.download;
        preload(index + 1);
        preload(index - 1);
    };

    const open = (position, trigger) => {
        opener = trigger;
        show(position);
        dialog.showModal();
        document.body.classList.add('fg-lightbox-open');
    };

    items.forEach((item, position) => item.addEventListener('click', event => {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return;
        event.preventDefault();
        open(position, item);
    }));

    dialog.addEventListener('click', event => {
        const action = event.target.closest('[data-action]')?.dataset.action;
        if (action === 'close') dialog.close();
        else if (action === 'next') show(index + 1);
        else if (action === 'prev') show(index - 1);
        else if (event.target === dialog) dialog.close();
    });

    dialog.addEventListener('keydown', event => {
        if (event.key === 'ArrowRight') { event.preventDefault(); show(index + 1); }
        else if (event.key === 'ArrowLeft') { event.preventDefault(); show(index - 1); }
        else if (event.key === 'Home') { event.preventDefault(); show(0); }
        else if (event.key === 'End') { event.preventDefault(); show(items.length - 1); }
    });

    dialog.addEventListener('touchstart', event => {
        touchStart = event.touches.length === 1 ? event.touches[0].clientX : null;
    }, {passive: true});
    dialog.addEventListener('touchend', event => {
        if (touchStart === null) return;
        const distance = event.changedTouches[0].clientX - touchStart;
        if (Math.abs(distance) > 50) show(index + (distance < 0 ? 1 : -1));
        touchStart = null;
    }, {passive: true});

    dialog.addEventListener('close', () => {
        document.body.classList.remove('fg-lightbox-open');
        image.removeAttribute('src');
        opener?.focus();
    });
})();
