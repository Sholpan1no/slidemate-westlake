#!/usr/bin/env python3
"""Run the six requested Plain LLM lectures in order, preserving each result."""
import run_remaining_plain_llm as batch

batch.BATCH_ID = 'final-six-20261127'
batch.LECTURES = (
    ('MIT—introduction_to_Comparative_Politics.pdf', 'mit_comparative_politics'),
    ('MIT—Classics_of_Western_Philosophy.pdf', 'mit_western_philosophy'),
    ('Georgia_State_University—Research_and_Data_Ethics.pdf', 'gsu_research_data_ethics'),
    ('University_of_Pennsylvania—Programming Systems.pdf', 'upenn_programming_systems'),
    ('princeton_uni_cos330.pdf', 'princeton_cos330'),
    ('beijing_normal_uni.pdf', 'beijing_normal_uni'),
)

if __name__ == '__main__':
    batch.main()
