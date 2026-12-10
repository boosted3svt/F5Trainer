// Match the VIP requirement to the requested workload before form submission.
const requests = document.querySelector('input[name="requests"]');
const virtual = document.querySelector('select[name="virtual"]');
if (requests && virtual) {
    const update = () => {
        virtual.required = Number(requests.value) > 0;
    };
    requests.min = "0";
    requests.step = "1";
    requests.addEventListener("input", update);
    update();
}
