// Apply the sort order as soon as it changes; the form still works without JavaScript.
document.querySelectorAll('select[data-fg-autosubmit]').forEach(select => {
    select.addEventListener('change', () => select.form.requestSubmit());
});
