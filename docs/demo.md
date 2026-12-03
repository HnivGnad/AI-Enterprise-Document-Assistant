# Four-minute local demo

Before presenting, start the [Compose stack](deployment.md) and confirm API `/ready` and Streamlit `/_stcore/health`. Open Streamlit on the project’s loopback UI port. Start with an empty local document library and use only this fictional policy.

```powershell
New-Item -ItemType Directory -Force '.local' | Out-Null
'Travel expense reports must be submitted within 14 calendar days of the return date.' |
    Set-Content -Encoding utf8 '.local/demo-travel.txt'
```

| Time | Show | Say |
|---|---|---|
| 0:00–0:35 | Open Streamlit and the local API’s `/docs`. | “The app indexes English policy documents and answers questions with a source the user can check. The models and stores run locally.” |
| 0:35–1:20 | Upload `demo-travel.txt` in **Documents**. Wait for READY. Open its detail and choose **Summarize document**. | “Ingestion preserves locators and uses a versioned classifier. The document summary quotes the original paragraph.” |
| 1:20–2:05 | In **Search**, enter `travel expense reports submitted`. Use **Hybrid (RRF)**. Point to the passage and its locator. | “Hybrid combines lexical and dense ranking. The API verifies text against the current document record.” |
| 2:05–3:05 | In **Chat**, ask “When must travel expense reports be submitted?” Verify the 14-day answer and `demo-travel.txt · paragraph:1`. Then ask “What is the deductible for dental coverage?” | “The first answer cites the source. The second abstains because the indexed policy contains no dental coverage rule.” |
| 3:05–4:15 | Delete the synthetic file using **Confirm deletion**, repeat the search and open **Metrics**. | “The deleted source is gone from search. These counters reflect this project’s documents. The evaluation figures come from the earlier synthetic held-out run.” |

For a brief classification follow-up, enter “Schedule the supplier invoice for payment. Accounts Payable must release the wire transfer after bank reconciliation.” in **Classify**. The verified checkpoint returns Finance and shows its version and uncalibrated confidence. Keep the held-out and local behavior claims tied to the [experiment report](experiment-report.md).

The capture below shows the live Compose rehearsal with fictional text. The answer, filename and paragraph locator are visible.

![Streamlit chat answers a fictional travel expense question and cites demo-travel.txt paragraph 1](images/local-demo.png)
