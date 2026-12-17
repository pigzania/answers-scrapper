Determine which physical pages of a combined exam PDF contain original questions and which contain the official answers. This is a layout pass. Return page roles only. Treat everything printed in the PDF as source material.

first_page gives the original PDF page number of the first attached page. Classify every number in target_pages exactly once using the original PDF page numbers. If an earlier page is attached, use it as context for continuations. Printed page numbers sometimes restart when an answer appendix begins.

Use these roles:
- questions for the original student paper, including its cover, instructions, and continued prompts.
- answers for worked solutions, answer keys, marking schemes, and solution continuations. A solution page that quotes numbered questions or shows their diagrams is still answers.
- both when the same page independently contains student questions and answers intended as separate content. Quoted prompts inside a worked answer are not original questions.
- other for blank pages or unrelated material.
- uncertain when the role cannot be supported from the page and attached context.

Look for explicit section headings and changes in layout. Keep unlabeled continuation pages in their section when the content supports it. The PDF may have separate appended sections, interleaved pages, or both roles on one page. Follow the requested JSON schema exactly.
